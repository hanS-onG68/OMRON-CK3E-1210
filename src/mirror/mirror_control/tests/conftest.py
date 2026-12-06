import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import asyncio
import numpy as np
import pytest
from collections import deque
from unittest.mock import MagicMock, AsyncMock


@pytest.fixture(scope="session", autouse=True)
def qapp():
    """为所有 GUI / pyqtgraph 测试提供 QApplication"""
    try:
        from PySide2.QtWidgets import QApplication
    except ImportError:
        pytest.skip("PySide2 not installed")
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def visualizer_stub():
    """
    构造一个绕过 __init__ 的 HexagonSensorVisualizer。
    只注入几何/可视化/统计逻辑需要的属性，不触碰硬件。
    """
    try:
        from mirror.mirror_control.mirrors_monitor import HexagonSensorVisualizer  # ← 请按实际情况替换
    except ImportError:
        pytest.skip("mirrors_monitor module not importable")
    v = HexagonSensorVisualizer.__new__(HexagonSensorVisualizer)

    # --- 几何 ---
    v.flat_to_flat = 1.0
    v.side_length = v.flat_to_flat / np.sqrt(3)
    v.mirror_count = 6
    v.actuators_per_mirror = 25
    v.hexagon_centers = v.calculate_hexagon_centers()
    v.sensor_positions = np.array(v.calculate_hexagon_layout())

    # --- 传感器 / 电机数据 ---
    v.sensor_data = np.zeros((6, 25))
    v.motor_status = np.full((6, 25), True, dtype=bool)
    v.change_val = np.zeros((6, 25))
    v.radial_mask = np.array([j != 0 and j % 2 == 0 for j in range(25)])

    # --- 阈值与筛选 ---
    v.radial_threshold = 80
    v.axial_threshold = 20
    v.is_check_over_limit_sensor = False
    v.mirror_visible = np.full((6, 25), True, dtype=bool)
    v.actuator_visible = np.full((6, 25), True, dtype=bool)
    v.is_over_limit = np.zeros((6, 25), dtype=bool)

    # --- 颜色 ---
    from PySide2.QtGui import QColor
    v.motor_status_green = QColor(0, 255, 0)
    v.motor_status_red = QColor(255, 0, 0)
    v.sensor_position_colors = np.empty((6, 25, 4), dtype=np.uint8)
    v.normalized = np.empty((6, 25), dtype=float)
    import pyqtgraph as pg
    v.current_colormap = pg.colormap.get("viridis")
    v.lut = v.current_colormap.getLookupTable(nPts=256, alpha=True)

    # --- 避免 update_visualization 因 None 崩掉 ---
    v.cmap_combo = MagicMock()
    v.radial_threshold_slider = None
    v.axial_threshold_slider = None
    v.filter_check = None
    v.mir_check = np.empty(6, dtype=object)
    v.mir_loop_control_check = np.empty(6, dtype=object)
    v.mir_enabled = np.full(6, False, dtype=bool)
    v.mir_loop_control_enabled = np.full(6, False, dtype=bool)
    return v


@pytest.fixture
def controller_stub():
    """
    构造一个绕过 __init__ 的 MirrorsController。
    注入闭环保留逻辑需要的属性，不建连接、不建共享内存。
    """
    try:
        from mirror.mirror_control.mirror_controller import MirrorsController
    except ImportError:
        pytest.skip("MirrorsController not importable")
    mc = MirrorsController.__new__(MirrorsController)

    cols = np.arange(25).reshape(1, -1)
    multiplier = np.where((cols % 2 == 0) & (cols != 0), 100.0, 20.0)
    mc.Force_limit_pos = np.ones((6, 25)) * multiplier
    mc.Force_limit_neg = -np.ones((6, 25)) * multiplier
    mc.Steps = np.zeros((6, 25))
    mc.steps_limit = 5.0
    mc._axis_idx = np.arange(150).reshape(6, 25)
    mc._sensor_idx = np.arange(150)
    mc._cmds_history = deque()
    mc._cmds_window = 60.0
    mc._motors_status_history = deque()
    mc.motors_status = np.full((6, 25), True, dtype=bool)
    mc.Available = np.full((6, 25), True, dtype=bool)
    mc.is_loop_control_enabled = np.full((6, 25), True, dtype=bool)
    mc.K_p = np.ones((6, 25))
    mc.Threshold = np.zeros((6, 25))
    mc.Force_timeout = 5.0
    mc.Force = np.zeros((6, 25))
    mc.Force_TS = np.zeros((6, 25))
    mc.Target = np.zeros((6, 25))
    mc.logger = MagicMock()
    mc.Controllers = {}
    return mc