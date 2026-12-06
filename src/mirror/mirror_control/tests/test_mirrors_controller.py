import asyncio
import numpy as np
import pytest
from collections import deque
from unittest.mock import MagicMock, AsyncMock


# -----------------------------------------------------------------------------
# 力限幅
# -----------------------------------------------------------------------------
class TestForceLimits:

    def test_limit_multiplier_pattern(self, controller_stub):
        mc = controller_stub
        # 索引 0：轴向 → 20
        assert mc.Force_limit_pos[0, 0] == 20.0
        assert mc.Force_limit_neg[0, 0] == -20.0
        # 奇数索引 → 20
        assert mc.Force_limit_pos[0, 1] == 20.0
        assert mc.Force_limit_pos[0, 3] == 20.0
        # 偶数非零索引 → 100
        assert mc.Force_limit_pos[0, 2] == 100.0
        assert mc.Force_limit_pos[0, 24] == 100.0

    def test_all_mirrors_share_limit(self, controller_stub):
        mc = controller_stub
        for m in range(6):
            assert mc.Force_limit_pos[m, 2] == 100.0
            assert mc.Force_limit_neg[m, 1] == -20.0


# -----------------------------------------------------------------------------
# 电机命令构造
# -----------------------------------------------------------------------------
class TestBuildMotorCommands:

    def test_empty_steps_produces_no_commands(self, controller_stub):
        mc = controller_stub
        exec_cmds, enable_cmds = mc.build_motor_commands()
        assert exec_cmds == {}
        assert enable_cmds == {}

    def test_single_mirror_two_axes(self, controller_stub):
        mc = controller_stub
        mc.Steps[0, 0] = 10.0
        mc.Steps[0, 2] = -5.0
        exec_cmds, enable_cmds = mc.build_motor_commands()

        assert 0 in exec_cmds
        assert "#00J:10" in exec_cmds[0]
        assert "#02J:-5" in exec_cmds[0]
        # 使能命令
        assert "#00J/" in enable_cmds[0]
        assert "#02J/" in enable_cmds[0]
        # 其他 mirror 不出现
        assert list(exec_cmds.keys()) == [0]

    def test_float_step_truncated_by_int(self, controller_stub):
        """代码中 int(self.Steps[...]) 会截断小数"""
        mc = controller_stub
        mc.Steps[0, 0] = 10.9
        exec_cmds, _ = mc.build_motor_commands()
        assert "#00J:10" in exec_cmds[0]

    def test_multiple_mirrors(self, controller_stub):
        mc = controller_stub
        mc.Steps[0, 5] = 3
        mc.Steps[3, 7] = -2
        exec_cmds, enable_cmds = mc.build_motor_commands()
        assert set(exec_cmds.keys()) == {0, 3}
        assert "#05J:3" in exec_cmds[0]
        expected_axis = mc._axis_idx[3, 7]
        assert f"#{expected_axis:02d}J:-2" in exec_cmds[3]


# -----------------------------------------------------------------------------
# get_force（共享内存视图）
# -----------------------------------------------------------------------------
class TestGetForce:

    def test_reshape_and_change_val(self, controller_stub):
        mc = controller_stub
        mc._data = np.arange(150, dtype=float)
        mc._timestamp = np.arange(150, dtype=float) + 1000
        from mirror.mirror_control.mirror_controller import MirrorsController
        MirrorsController.Target = np.zeros((6, 25)) 

        Force, Force_TS = mc.get_force()

        assert Force.shape == (6, 25)
        assert Force_TS.shape == (6, 25)
        assert np.array_equal(Force, np.arange(150).reshape(6, 25))
        assert np.allclose(mc.change_va, Force - mc.Target)

    def test_nan_propagates(self, controller_stub):
        mc = controller_stub
        mc._data = np.full(150, np.nan)
        mc._timestamp = np.zeros(150)
        from mirror.mirror_control.mirror_controller import MirrorsController
        MirrorsController.Target = np.zeros((6, 25)) 
        Force, _ = mc.get_force()
        assert np.isnan(Force).all()
        assert np.isnan(mc.change_va).all()


# -----------------------------------------------------------------------------
# execute_commands
# -----------------------------------------------------------------------------
class TestExecuteCommands:

    @pytest.mark.asyncio
    async def test_empty_returns_empty(self, controller_stub):
        mc = controller_stub
        result = await mc.execute_commands({})
        assert result == {}

    @pytest.mark.asyncio
    async def test_success(self, controller_stub):
        mc = controller_stub
        ctrl = MagicMock()
        ctrl.exec_command = AsyncMock(return_value=(True, ["ok"]))
        mc.Controllers = {0: ctrl}

        result = await mc.execute_commands({0: "#01J:5"})
        assert result == {0: True}
        ctrl.exec_command.assert_awaited_once_with("#01J:5")

    @pytest.mark.asyncio
    async def test_failure_is_reported(self, controller_stub):
        mc = controller_stub
        ctrl = MagicMock()
        ctrl.exec_command = AsyncMock(return_value=(False, ["err"]))
        mc.Controllers = {0: ctrl}

        result = await mc.execute_commands({0: "#01J:5"})
        assert result == {0: False}
        mc.logger.warning.assert_called()

    @pytest.mark.asyncio
    async def test_exception_isolated(self, controller_stub):
        """单个 controller 抛异常不能影响其余"""
        mc = controller_stub
        good = MagicMock()
        good.exec_command = AsyncMock(return_value=(True, []))
        bad = MagicMock()
        bad.exec_command = AsyncMock(side_effect=RuntimeError("boom"))
        mc.Controllers = {0: good, 1: bad}

        result = await mc.execute_commands({0: "#01J:1", 1: "#02J:1"})
        assert result[0] is True
        assert result[1] is False

    @pytest.mark.asyncio
    async def test_timeout_returns_false(self, controller_stub):
        mc = controller_stub

        async def slow(cmd):
            await asyncio.sleep(10)
            return True, []

        ctrl = MagicMock()
        ctrl.exec_command = slow
        mc.Controllers = {0: ctrl}

        result = await mc.execute_commands({0: "#01J:1"}, timeout=0.05)
        assert result == {0: False}


# -----------------------------------------------------------------------------
# check_motors_status
# -----------------------------------------------------------------------------
class TestCheckMotorsStatus:

    @pytest.mark.asyncio
    async def test_no_action_within_window(self, controller_stub):
        mc = controller_stub
        await mc.check_motors_status(100.0, {})
        assert len(mc._cmds_history) == 1
        mc.logger.error.assert_not_called()

    @pytest.mark.asyncio
    async def test_detects_stuck_motor(self, controller_stub):
        mc = controller_stub
        mc._cmds_window = 60.0
        steps = np.zeros((6, 25))
        steps[0, 3] = 5.0
        mc.Steps = steps.copy()
        # 60 秒窗口内每 3 秒都有非零步数
        for t in np.arange(100, 200, 3):
            mc._cmds_history.append((t, {0: "#03J:5"}, steps.copy()))

        ctrl = MagicMock()
        ctrl.is_connected = True
        ctrl.exec_command = AsyncMock(return_value=(True, []))
        mc.Controllers = {0: ctrl}

        await mc.check_motors_status(200.0, {0: "#03J:5"})

        assert mc.motors_status[0, 3] == False
        mc.logger.error.assert_called()
        expected_motor_id = mc._axis_idx[0, 3]
        ctrl.exec_command.assert_any_await(f"#{expected_motor_id}k")

    @pytest.mark.asyncio
    async def test_all_empty_commands_is_ok(self, controller_stub):
        mc = controller_stub
        mc._cmds_window = 60.0
        mc.Steps = np.zeros((6, 25))
        for t in np.arange(100, 200, 3):
            mc._cmds_history.append((t, {}, np.zeros((6, 25))))

        await mc.check_motors_status(200.0, {})

        mc.logger.error.assert_not_called()
        mc.logger.info.assert_called()  # “过去 xx 秒内有 n 次无电机命令”

    @pytest.mark.asyncio
    async def test_detects_multiple_stuck(self, controller_stub):
        mc = controller_stub
        mc._cmds_window = 60.0
        steps = np.zeros((6, 25))
        steps[0, 1] = 1.0
        steps[2, 7] = 1.0
        mc.Steps = steps.copy()
        for t in np.arange(100, 200, 3):
            mc._cmds_history.append((t, {0: "x", 2: "y"}, steps.copy()))

        ctrl = MagicMock()
        ctrl.is_connected = True
        ctrl.exec_command = AsyncMock(return_value=(True, []))
        mc.Controllers = {0: ctrl, 2: ctrl}

        await mc.check_motors_status(200.0, {0: "x", 2: "y"})

        assert not mc.motors_status[0, 1]
        assert not mc.motors_status[2, 7]
        # 且其他位置正常
        assert mc.motors_status[1, 1]


# -----------------------------------------------------------------------------
# reset_motor_status
# -----------------------------------------------------------------------------
class TestResetMotorStatus:

    @pytest.mark.asyncio
    async def test_first_call_only_records_ts(self, controller_stub):
        mc = controller_stub
        mc.motors_status[0, 0] = False
        await mc.reset_motor_status(1000.0)
        assert len(mc._motors_status_history) == 1
        assert mc.motors_status[0, 0] == False

    @pytest.mark.asyncio
    async def test_no_reset_before_1h(self, controller_stub):
        mc = controller_stub
        mc.motors_status[0, 0] = False
        mc._motors_status_history.append(1000.0)
        await mc.reset_motor_status(1000.0 + 1800)  # 30 分钟
        assert mc.motors_status[0, 0] == False

    @pytest.mark.asyncio
    async def test_reset_after_1h(self, controller_stub):
        mc = controller_stub
        mc.motors_status[0, 0] = False
        mc._motors_status_history.append(0.0)
        await mc.reset_motor_status(3601.0)  # 超过 60*60
        assert mc.motors_status[0, 0] == True
        mc.logger.info.assert_called()


# -----------------------------------------------------------------------------
# valid_mask / Steps 计算逻辑（契约测试）
# -----------------------------------------------------------------------------
class TestControlLoopMath:
    """
    复现 run() 里的 valid_mask / Steps 计算，检验：
      - NaN 的 Force 被过滤
      - 超时数据被过滤
      - 电机异常被过滤
      - 阈值内的 Error 不产生步数
      - 步数被 steps_limit 限制
    """

    def _compute_steps(self, mc, now=None):
        import time as _time
        now = now or _time.time()
        Error = mc.Target - mc.Force
        raw = Error * mc.K_p
        valid_mask = (
            mc.Available
            & mc.is_loop_control_enabled
            & mc.motors_status
            & ~np.isnan(mc.Force)
            & (mc.Target > mc.Force_limit_neg) & (mc.Target < mc.Force_limit_pos)
            & (mc.Force > mc.Force_limit_neg) & (mc.Force < mc.Force_limit_pos)
            & (now - mc.Force_TS < mc.Force_timeout)
        )
        need_move = valid_mask & (np.abs(Error) > mc.Threshold)
        return np.where(need_move, np.clip(raw, -mc.steps_limit, mc.steps_limit), 0.0)

    def test_nan_force_ignored(self, controller_stub):
        mc = controller_stub
        mc.Force[:] = 10.0
        mc.Force[0, 0] = np.nan
        mc.Force_TS[:] = 1e18  # 时间戳足够新
        import time
        Steps = self._compute_steps(mc, now=time.time())
        assert Steps[0, 0] == 0.0
        assert Steps[0, 1] != 0.0

    def test_timeout_ignored(self, controller_stub):
        mc = controller_stub
        mc.Force[:] = 10.0
        mc.Force_TS[:] = 0.0          # 很久以前
        Steps = self._compute_steps(mc, now=1e6)
        assert (Steps == 0).all()

    def test_motor_fault_blocks_steps(self, controller_stub):
        mc = controller_stub
        import time
        mc.Force[:] = 10.0
        mc.Force_TS[:] = time.time()
        mc.motors_status[0, 0] = False
        Steps = self._compute_steps(mc)
        assert Steps[0, 0] == 0.0
        assert Steps[0, 1] != 0.0

    def test_within_threshold_no_step(self, controller_stub):
        mc = controller_stub
        import time
        mc.Force[:] = 0.5
        mc.Force_TS[:] = time.time()
        mc.Threshold[:] = 1.0
        Steps = self._compute_steps(mc)
        assert (Steps == 0).all()

    def test_step_clipped_to_limit(self, controller_stub):
        mc = controller_stub
        import time
        mc.Force[:] = -19.0 
        mc.Target[:] = 19.0
        mc.K_p[:] = 1.0        # 确保增益为1，方便计算步数
        mc.Force_TS[:] = time.time()
        mc.steps_limit = 5.0
        Steps = self._compute_steps(mc)
        # 步数被裁剪到 [-5, 5]
        assert (np.abs(Steps) <= 5.0).all()
        assert (Steps[0, 1] == 5.0)

    def test_loop_control_disabled_blocks_steps(self, controller_stub):
        mc = controller_stub
        import time
        mc.Force[:] = 10.0
        mc.Force_TS[:] = time.time()
        mc.is_loop_control_enabled[0] = False
        Steps = self._compute_steps(mc)
        assert (Steps[0] == 0).all()
        assert (Steps[1] != 0).any()