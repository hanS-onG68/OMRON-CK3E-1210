import asyncio
import numpy as np
import pytest
from unittest.mock import MagicMock, AsyncMock, patch


# -----------------------------------------------------------------------------
# 几何布局
# -----------------------------------------------------------------------------
class TestHexagonGeometry:

    def test_centers_count(self, visualizer_stub):
        centers = visualizer_stub.calculate_hexagon_centers()
        assert len(centers) == 7

    def test_center_mirror_at_origin(self, visualizer_stub):
        assert visualizer_stub.calculate_hexagon_centers()[0] == (0, 0)

    def test_surrounding_centers_radius(self, visualizer_stub):
        """6 个周边子镜距离中心 = flat_to_flat"""
        centers = visualizer_stub.calculate_hexagon_centers()
        for cx, cy in centers[1:]:
            assert np.hypot(cx, cy) == pytest.approx(visualizer_stub.flat_to_flat)

    def test_surrounding_centers_angles(self, visualizer_stub):
        centers = visualizer_stub.calculate_hexagon_centers()
        expected = [90, 30, -30, -90, -150, -210]
        for (cx, cy), exp in zip(centers[1:], expected):
            ang = np.degrees(np.arctan2(cy, cx))
            diff = (ang - exp + 180) % 360 - 180
            assert abs(diff) < 1e-6

    def test_layout_shape(self, visualizer_stub):
        positions = visualizer_stub.calculate_hexagon_layout()
        assert len(positions) == 6
        for p in positions:
            assert len(p) == 25

    def test_layout_first_point_is_center(self, visualizer_stub):
        positions = visualizer_stub.calculate_hexagon_layout()
        for i, (cx, cy) in enumerate(visualizer_stub.hexagon_centers[1:]):
            assert positions[i][0] == pytest.approx((cx, cy))

    def test_layout_inner_outer_radii(self, visualizer_stub):
        v = visualizer_stub
        positions = v.calculate_hexagon_layout()
        cx, cy = v.hexagon_centers[1]
        inner_r = v.side_length * 0.46
        outer_r = v.side_length * 0.75
        # index 1 = 外圈 (0°), index 2 = 内圈 (0°)
        p_outer = positions[0][1]
        p_inner = positions[0][2]
        assert np.hypot(p_outer[0] - cx, p_outer[1] - cy) == pytest.approx(outer_r)
        assert np.hypot(p_inner[0] - cx, p_inner[1] - cy) == pytest.approx(inner_r)

    def test_radial_mask_pattern(self, visualizer_stub):
        """偶数非零 = 径向(True)，其余 = 轴向(False)"""
        expected = [j != 0 and j % 2 == 0 for j in range(25)]
        assert visualizer_stub.radial_mask.tolist() == expected


# -----------------------------------------------------------------------------
# 阈值 / 可见性筛选
# -----------------------------------------------------------------------------
class TestVisibilityFilter:

    def test_no_filter_shows_all(self, visualizer_stub):
        v = visualizer_stub
        v.is_check_over_limit_sensor = False
        v.get_actuator_visible()
        assert v.actuator_visible.all()

    def test_radial_over_limit_detected(self, visualizer_stub):
        v = visualizer_stub
        v.sensor_data[0, 2] = 81.0    # 径向，> 80
        v.sensor_data[0, 4] = -81.0   # 径向，< -80
        v.sensor_data[0, 1] = 0.0     # 轴向，正常
        v.get_actuator_visible()
        assert v.is_over_limit[0, 2]
        assert v.is_over_limit[0, 4]
        assert not v.is_over_limit[0, 1]

    def test_axial_over_limit_detected(self, visualizer_stub):
        v = visualizer_stub
        v.sensor_data[0, 1] = 21.0    # 轴向 > 20
        v.sensor_data[0, 3] = -21.0   # 轴向 < -20
        v.get_actuator_visible()
        assert v.is_over_limit[0, 1]
        assert v.is_over_limit[0, 3]

    def test_boundary_is_over_limit(self, visualizer_stub):
        """代码采用严格小于，等于阈值算超限"""
        v = visualizer_stub
        v.sensor_data[0, 2] = 80.0
        v.get_actuator_visible()
        assert v.is_over_limit[0, 2] is np.bool_(True)

    def test_filter_on_only_shows_over_limit(self, visualizer_stub):
        v = visualizer_stub
        v.is_check_over_limit_sensor = True
        v.sensor_data[0, 2] = 100.0
        v.get_actuator_visible()
        assert v.actuator_visible[0, 2]
        # 其余传感器不超限
        assert not v.actuator_visible[0, 1]
        assert not v.actuator_visible[0, 3]

    def test_mirror_disabled_hides_all_sensors(self, visualizer_stub):
        v = visualizer_stub
        v.mirror_visible[2] = False
        v.get_actuator_visible()
        assert not v.actuator_visible[2].any()
        assert v.actuator_visible[0].all()


# -----------------------------------------------------------------------------
# 颜色映射
# -----------------------------------------------------------------------------
class TestColorMapping:

    def test_normalization_center_values(self, visualizer_stub):
        """值为 0 时 → 归一化 0.5"""
        v = visualizer_stub
        v.sensor_data[:] = 0.0
        v.get_actuator_visible()
        v.get_sensor_position_point_color()
        assert np.allclose(v.normalized, 0.5)

    def test_normalization_clipping(self, visualizer_stub):
        """超范围的值会被裁剪到 [0, 1]"""
        v = visualizer_stub
        v.sensor_data[:] = 0.0
        v.sensor_data[0, 2] = 1000.0    # 径向，远超 100
        v.sensor_data[0, 1] = -1000.0   # 轴向，远超 -20
        v.get_actuator_visible()
        v.get_sensor_position_point_color()
        assert v.normalized[0, 2] == pytest.approx(1.0)
        assert v.normalized[0, 1] == pytest.approx(0.0)
        assert (v.normalized >= 0).all() and (v.normalized <= 1).all()

    def test_nan_set_to_gray(self, visualizer_stub):
        v = visualizer_stub
        v.sensor_data[:] = 0.0
        v.sensor_data[1, 5] = np.nan
        v.get_actuator_visible()
        v.get_sensor_position_point_color()
        assert (v.sensor_position_colors[1, 5] == [128, 128, 128, 255]).all()

    def test_motor_status_colors(self, visualizer_stub):
        v = visualizer_stub
        v.motor_status[:] = True
        v.motor_status[0, 5] = False
        v.motor_status_colors = np.empty((6, 25), dtype=object)
        v.get_motor_status_color()
        assert v.motor_status_colors[0, 0] == v.motor_status_green
        assert v.motor_status_colors[0, 5] == v.motor_status_red


# -----------------------------------------------------------------------------
# 统计
# -----------------------------------------------------------------------------
class TestStatistics:

    def test_global_statistics(self, visualizer_stub):
        v = visualizer_stub
        v.sensor_data = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
        v.min_label = MagicMock()
        v.max_label = MagicMock()
        v.avg_label = MagicMock()
        v.std_label = MagicMock()
        v.update_global_statistics()
        assert "1.00" in v.min_label.setText.call_args[0][0]
        assert "6.00" in v.max_label.setText.call_args[0][0]
        assert "3.50" in v.avg_label.setText.call_args[0][0]

    def test_mirror_statistics(self, visualizer_stub):
        v = visualizer_stub
        v.sensor_data = np.arange(150, dtype=float).reshape(6, 25)
        v.mirror_stats_labels = []
        for _ in range(6):
            v.mirror_stats_labels.append({
                "min": MagicMock(), "max": MagicMock(),
                "avg": MagicMock(), "std": MagicMock(),
            })
        v.update_mirror_statistics()
        # 子镜 0 的 min = 0, max = 24, avg = 12
        assert "0.00" in v.mirror_stats_labels[0]["min"].setText.call_args[0][0]
        assert "24.00" in v.mirror_stats_labels[0]["max"].setText.call_args[0][0]
        assert "12.00" in v.mirror_stats_labels[0]["avg"].setText.call_args[0][0]


# -----------------------------------------------------------------------------
# 导出
# -----------------------------------------------------------------------------
class TestExport:

    def test_export_writes_correct_row_count(self, visualizer_stub, tmp_path):
        v = visualizer_stub
        v.sensor_positions = np.zeros((6, 25, 2))
        v.sensor_data = np.zeros((6, 25))
        v.radial_threshold_slider = MagicMock(**{"value.return_value": 80})
        v.axial_threshold_slider = MagicMock(**{"value.return_value": 20})
        out = tmp_path / "sensors.csv"

        with patch("PySide2.QtWidgets.QFileDialog.getSaveFileName",
                   return_value=(str(out), "")), \
             patch("PySide2.QtWidgets.QMessageBox.information"):
            v.export_data()

        assert out.exists()
        lines = out.read_text().splitlines()
        assert len(lines) == 151  # header + 150 rows
        assert "传感器ID" in lines[0]


# -----------------------------------------------------------------------------
# 异步：is_loop_control
# -----------------------------------------------------------------------------
class TestIsLoopControl:

    @pytest.mark.asyncio
    async def test_unchecked_mirror_sends_stop(self, visualizer_stub):
        v = visualizer_stub
        v.mir_loop_control_check = [MagicMock() for _ in range(6)]
        for cb in v.mir_loop_control_check:
            cb.isChecked.return_value = False

        ctrl = MagicMock()
        ctrl.is_connected = True
        ctrl.exec_command = AsyncMock(return_value=(True, []))
        v.mirror = MagicMock()
        v.mirror.Controllers = {i: ctrl for i in range(6)}
        v.logger = MagicMock()

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(v.is_loop_control(), timeout=0.05)

        # 每个 mirror 都被调用了停止指令
        assert ctrl.exec_command.call_count == 6
        ctrl.exec_command.assert_any_call("#1..25k")

    @pytest.mark.asyncio
    async def test_checked_mirror_skips_stop(self, visualizer_stub):
        v = visualizer_stub
        v.mir_loop_control_check = [MagicMock() for _ in range(6)]
        for cb in v.mir_loop_control_check:
            cb.isChecked.return_value = True  # 全部勾选 = 参与闭环

        ctrl = MagicMock()
        ctrl.is_connected = True
        ctrl.exec_command = AsyncMock(return_value=(True, []))
        v.mirror = MagicMock()
        v.mirror.Controllers = {i: ctrl for i in range(6)}
        v.logger = MagicMock()

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(v.is_loop_control(), timeout=0.05)

        ctrl.exec_command.assert_not_called()