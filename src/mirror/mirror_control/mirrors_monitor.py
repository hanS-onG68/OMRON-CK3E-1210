import sys, atexit, asyncio, traceback,signal
import numpy as np
from PySide2.QtWidgets import *
from PySide2.QtCore import *
from PySide2.QtGui import *
import pyqtgraph as pg
from typing import List, Tuple
import random  # 用于模拟传感器数据
from mirror.mirror_control.mirror_controller import MirrorsController
from mirror.mirror_control.config import Actuator2Pon_Map

# 设置pyqtgraph选项
pg.setConfigOptions(antialias=True, useOpenGL=True)  # 启用OpenGL加速

class HexagonSensorVisualizer(QMainWindow):
    """六边形传感器可视化主窗口"""
    def __init__(self):
        super().__init__()
        self.actuators_per_mirror = 25  #（中心镜不部署传感器,每个边缘子镜的传感器数量）
        self.mirror_count = 6           # 6个边缘子镜
        self.mirror = MirrorsController(is_domestic=True)   # 国产放大器
        self.sensor_data = self.mirror.Force                # 传感器数据
        self.motor_status = self.mirror.motors_status       # 电机的状态：true表示正常，false表示故障
        self.change_val = self.mirror.change_va
        self.logger = self.mirror.logger
        self.close_future = None  # 用于在窗口关闭时触发的Future对象
        
        # 几何参数：对边距离2米
        self.flat_to_flat = 1                          # 对边距离
        self.side_length = self.flat_to_flat / np.sqrt(3)   # 边长 ≈ 1.1547米
        
        self.hexagon_centers = self.calculate_hexagon_centers()            # 各个子镜的中心位置（x,y) - 蜂巢紧密排列
        self.sensor_positions = np.array(self.calculate_hexagon_layout())  # 各个传感器的位置坐标（x,y): 依次从物理标定的边缘子镜1~边缘子镜6，子镜1的逻辑0（即self.sensor_positions[0,0]）对应mirror.Force[0][0]; 形状：6x25x2
        
        # 保存初始视图范围
        self.initial_view_range = None
        
        # 初始化属性
        self.min_label = None
        self.max_label = None
        self.avg_label = None
        self.std_label = None
        self.cmap_combo = None
        self.filter_check = None
        self.is_check_over_limit_sensor = False   # 是否筛选超限传感器
        self.radial_threshold_slider = None
        self.axial_threshold_slider = None
        self.radial_threshold = 80
        self.axial_threshold = 20
        self.radial_threshold_label = None
        self.axial_threshold_label = None
        self.response_func_dialog = None
        
        # 性能优化：预创建对象池
        self.connection_lines = []
        self.hexagon_items = []
        
        # 分子镜统计标签
        self.mirror_stats_labels = []
        self.mir_enabled = np.full(shape=self.mirror_count, fill_value=False)   # 用于存储每个边缘子镜的启用状态
        self.mir_check = np.empty(shape=self.mirror_count, dtype=object)        # 用于存储每个边缘子镜的复选框
        self.mirror_visible = np.full(shape=(self.mirror_count, self.actuators_per_mirror), fill_value=False)   # 用于存储每个边缘子镜的可见性状态, 默认都不可见
        self.actuator_visible = np.full(shape=(self.mirror_count, self.actuators_per_mirror), fill_value=False) # 用于存储每个促动器的可见性状态, 默认都不可见
        self.mir_loop_control_check = np.empty(shape=self.mirror_count, dtype=object)        # 用于存储每个边缘子镜的闭环控制复选框
        self.mir_loop_control_enabled = np.full(shape=self.mirror_count, fill_value=False)   # 用于存储每个边缘子镜的闭环控制状态
        self.check_act = np.empty(shape=(self.mirror_count, self.actuators_per_mirror), dtype=object)   # 用于存储每个边缘子镜的25个促动器
        self.force_edit = np.empty((self.mirror_count, self.actuators_per_mirror), dtype=object)        # 用于存储每个边缘子镜的25个促动器对应的力输入框
    

        # 当前颜色映射
        self.current_colormap = pg.colormap.get('viridis')
        self.lut = self.current_colormap.getLookupTable(nPts=256, alpha=True)  # 获取LUT表
        self.motor_status_green = QColor(0, 255, 0)   # 电机正常为绿色
        self.motor_status_red =   QColor(255, 0, 0)   # 电机异常为红色
        
        self.setup_ui()
        
        # 设置定时器模拟实时数据更新
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_simulation_data)
        
        # 初始化
        self.initialize_scatter_textItem()

        # 保存初始视图范围
        self.save_initial_view_range()

    def set_close_future(self, close_future):
        """设置关闭窗口时的Future对象"""
        self.close_future = close_future
    def closeEvent(self, event):
        """窗口关闭事件处理"""
        if self.close_future and not self.close_future.done():
            self.close_future.set_result(None)  # 设置Future对象的结果，通知外部事件循环
        super().closeEvent(event)  # 接受关闭事件

    async def monitor_task(self):
        # 后台开启传感器数据处理流程
        try:
            await asyncio.gather(
                self.mirror.run(),
                self.update_displayer(),
                self.is_loop_control()
            )
        except Exception as e:
            print(f"出现异常：{str(e)}")
            traceback.print_exc()  

    def calculate_hexagon_centers(self):
        """计算7个六边形的中心位置 - 真正蜂巢紧密排列"""
        # 中心六边形
        centers = [(0, 0)]   # 中心子镜的中心位置
        
        # 中心间距 = 对边距离 = 2米
        center_distance = self.flat_to_flat  # 2.0米
        
        # 六个方向的角度（从水平向右开始，逆时针60°递增）
        angles = [90, 30, -30, -90, -150, -210]  # 边缘子镜的中心位置
        
        for angle in angles:
            # 将角度转换为弧度
            rad = np.radians(angle)
            x = center_distance * np.cos(rad)
            y = center_distance * np.sin(rad)
            centers.append((x, y)) 
        return centers

    def calculate_hexagon_layout(self) -> List[Tuple[float, float]]:
        """计算蜂窝状传感器布局坐标 - 蜂巢紧密排列"""
        positions = [[] for _ in range(6)]  # 6个空列表，分别对应6个周边子镜的传感器点位
        
        # 7个六边形的中心位置
        centers = self.hexagon_centers
        
        # 每个六边形内12个传感器的角度分布
        angles = np.linspace(0, 2*np.pi, 13)[:-1]  # 12个等分角度=2π/12=30°：0、30、60、90、120、150、180、210、240、270、300、330
        
        # 传感器到六边形中心的距离（内圈和外圈）
        inner_radius = self.side_length * 0.46  # 内圈半径
        outer_radius = self.side_length * 0.75  # 外圈半径 0.75
        
        # 只计算周围6个子镜的传感器（中心镜不部署传感器）
        for center_idx, (cx, cy) in enumerate(centers):
            if center_idx == 0:  # 跳过中心镜（镜1）
                continue
            positions[center_idx-1].append((cx, cy))
            for i, angle in enumerate(angles):
                x1 = cx + inner_radius * np.cos(angle)
                y1 = cy + inner_radius * np.sin(angle)
                x2 = cx + outer_radius * np.cos(angle)
                y2 = cy + outer_radius * np.sin(angle)
                positions[center_idx-1].append((x2, y2))   # 外圈：奇数下标
                positions[center_idx-1].append((x1, y1))   # 内圈：偶数下标
        return positions  
        # 一个子镜的25个传感器：
                #self.sensor_positions:    0     1     2    3     4     5    6     7    8     9    10    11    12   13    14   15    16    17   18    19    20   21    22   23    24 
                                        # 中心  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈  外圈  内圈
                                        #        0°   0°   30°   30°  60°   60°   90°   90°  120°  120°  150° 150°  180° 180°  210°  210° 240°  240°  270° 270°  300°  300° 330°  330°

    def get_available_colormaps(self):
        """获取可用的颜色映射列表 - 只保留三种"""
        # 只保留viridis、plasma、inferno三种颜色映射
        return ['viridis', 'plasma', 'inferno']
    
    def setup_ui(self):
        """设置用户界面"""
        self.setWindowTitle("传感器实时监控系统")
        
        # 获取屏幕尺寸，设置窗口大小
        screen = QApplication.primaryScreen().availableGeometry()
        self.setGeometry(100, 100, int(screen.width() * 0.5), int(screen.height() * 0.9))
        self.move(screen.left() + 50, screen.top() + 20)
        
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setSpacing(5)
        main_layout.setContentsMargins(5, 5, 5, 5)
        
        # 创建绘图区域
        plot_widget = self.create_plot_widget()
        
        # 创建控制面板
        control_panel = self.create_control_panel()
        
        # 添加到布局
        main_layout.addWidget(plot_widget, 5)
        main_layout.addWidget(control_panel, 1)
        
        # 设置控制面板固定宽度
        control_panel.setMinimumWidth(200)   # 保证不被压得太窄
        control_panel.setMaximumWidth(300)   # 可选：防止过宽
        
    def create_plot_widget(self) -> pg.GraphicsLayoutWidget:
        """创建pyqtgraph绘图部件"""
        plot_widget = pg.GraphicsLayoutWidget()
        plot_widget.setBackground('#0f0f0f')
        
        # 创建主绘图区域
        self.main_plot = plot_widget.addPlot(row=0, col=0)
        self.main_plot.setAspectLocked(True)
        # self.main_plot.setLabel('left', 'Y坐标 (米)')
        # self.main_plot.setLabel('bottom', 'X坐标 (米)')
        
        # 设置视图范围
        # self.main_plot.setXRange(-3.0, 3.0)
        # self.main_plot.setYRange(-3.0, 3.0)
        self.main_plot.hideAxis('left')    # 隐藏左侧Y轴标尺
        self.main_plot.hideAxis('bottom')  # 隐藏下方X轴标尺
        
        # 绘制六边形网格
        self.draw_hexagon_grid()
        
        # 创建散点图项（传感器点） # 性能优化：预创建散点图项对象池
        self.sensor_position_points = pg.ScatterPlotItem(
            pos=self.sensor_positions.reshape(-1, 2),  # 将二维数组展平为N x 2的形状
            size=16,
            pen=pg.mkPen('#ffffff', width=1.5),
            # pen=pg.mkPen(None),
            brush=pg.mkBrush(255, 255, 255, 180),
            # symbol='s',  # 方形
            pxMode=True # False：size 的单位是图表数据坐标。当你放大图表时，点会跟着变得巨大；缩小时点会变小。
        )
        # 创建散点图项（电机是否故障） # 性能优化：预创建散点图项对象池
        self.motor_status_points = pg.ScatterPlotItem(
            pos=self.sensor_positions.reshape(-1, 2),  # 将二维数组展平为N x 2的形状
            size=12,
            # pen=pg.mkPen(None),  # 无边框
            pen=pg.mkPen('#333333', width=.5),
            brush=pg.mkBrush(0, 255, 0),  # 填充绿色
            # offset=(20000, 0),  # ★ 黑科技：整个散点图向右平移 18 个屏幕像素
            # symbol='s'
            pxMode=True # true:size 的单位是屏幕像素。不管你怎么放大缩小图表，这个绿点的大小在屏幕上永远不变。
        )
        # transform = QTransform()
        # transform.translate(0.05, 0) 
        # self.motor_status_points.points().setTransform(transform)
        self.main_plot.addItem(self.sensor_position_points)
        self.main_plot.addItem(self.motor_status_points)
        
        # 颜色条
        self.colorbar = self.create_colorbar()
        plot_widget.addItem(self.colorbar, row=0, col=1)
        
        return plot_widget
    
    def save_initial_view_range(self):
        """保存初始视图范围"""
        view_range = self.main_plot.viewRange()
        if view_range:
            self.initial_view_range = {
                'x_range': (view_range[0][0], view_range[0][1]),
                'y_range': (view_range[1][0], view_range[1][1])
            }
    
    def restore_initial_view(self):
        """恢复初始视图范围"""
        if self.initial_view_range:
            self.main_plot.setXRange(*self.initial_view_range['x_range'])
            self.main_plot.setYRange(*self.initial_view_range['y_range'])
    
    def create_colorbar(self, color_value = 100) -> pg.ColorBarItem:
        """创建颜色条"""
        colorbar = pg.ColorBarItem(
            colorMap=self.current_colormap,
            orientation='vertical',  # vertical=垂直方向
            values=(0, 1),           # 色条显示的数值范围，决定刻度标签
            label='传感器数值',
            limits=(-color_value, color_value),  # 限制用户交互拖拽的范围
            interactive=False                    # 不需要用户拖拽调色条范围，关掉可避免误操作
        )
        return colorbar
    
    def update_colorbar(self):
        """更新颜色条的颜色映射"""
        if hasattr(self, 'colorbar'):
            self.colorbar.setColorMap(self.current_colormap)
    
    def draw_hexagon_grid(self):
        """绘制六边形网格背景和中心圆形"""
        def _get_hexagon_vertices(center_x, center_y):
            vertices = []
            for i in range(6):
                angle = 2 * np.pi/6 * i
                x = center_x + self.side_length * np.cos(angle)
                y = center_y + self.side_length * np.sin(angle)
                vertices.append((x, y))
            return vertices

        self.hexagon_items = []
        
        for idx, (cx, cy) in enumerate(self.hexagon_centers):
            # 如果是中心镜（镜0），绘制半径为1米的圆形
            if idx == 0:
                # 绘制圆形
                angles = np.linspace(0, 2*np.pi, 100)
                circle_x = cx + 0.3 * np.cos(angles)
                circle_y = cy + 0.3 * np.sin(angles)
                
                circle = pg.PlotDataItem(
                    circle_x, circle_y,
                    pen=pg.mkPen('#cccccc', width=2, style=Qt.SolidLine),
                    connect='all'
                )
                self.main_plot.addItem(circle)
                self.hexagon_items.append(circle)
                
                # 添加圆形中心标签
                circle_text = pg.TextItem(f"子镜{idx}", color='#ffaa00', anchor=(0.5, 0.5))
                circle_text.setPos(cx, cy)
                circle_text.setFont(QFont('Arial', 12))
                self.main_plot.addItem(circle_text)
                self.hexagon_items.append(circle_text)
                continue  # 跳过中心镜的六边形绘制
            vertices = _get_hexagon_vertices(cx, cy)   # 获取六边形顶点         
            vertices.append(vertices[0])               # 闭合六边形: 添加第一个顶点到末尾
            vertices_array = np.array(vertices)        # 转换为numpy数组
            # 创建六边形边界
            hex_line = pg.PlotDataItem(
                vertices_array[:, 0], 
                vertices_array[:, 1],
                pen=pg.mkPen('#4CAF50', width=2, style=Qt.SolidLine),
                connect='all'
            )
            self.main_plot.addItem(hex_line)
            self.hexagon_items.append(hex_line)
            
            # 添加六边形中心标签
            text = pg.TextItem(f"子镜{idx}", color='#4CAF50', anchor=(0.5, 1.5))
            text.setPos(cx, cy+0.01)
            text.setFont(QFont('Arial', 12))
            self.main_plot.addItem(text)
            self.hexagon_items.append(text)
    
    def create_control_panel(self) -> QWidget:
        """创建右侧控制面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(5)
        layout.setContentsMargins(5, 5, 5, 5)

        inner_widget = QWidget()
        inner_layout = QVBoxLayout(inner_widget)
        inner_layout.setSpacing(5)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        
        # 标题
        title = QLabel("传感器监视系统")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #4CAF50;")
        title.setAlignment(Qt.AlignCenter)
        inner_layout.addWidget(title)
        
        # 分隔线
        inner_layout.addWidget(self.create_h_line())

        # 视图控制
        view_group = QGroupBox("视图控制")
        view_layout = QVBoxLayout()
        
        restore_btn = QPushButton("还原视图 (恢复初始缩放)")
        restore_btn.clicked.connect(self.restore_initial_view)
        restore_btn.setStyleSheet("background-color: #4CAF50; color: white; padding: 5px;")
        view_layout.addWidget(restore_btn)
        
        view_info = QLabel("视图控制说明:")
        view_info.setStyleSheet("font-weight: bold; color: #cccccc;")
        view_layout.addWidget(view_info)
        
        view_instructions = QLabel(
            "• 鼠标滚轮: 缩放视图\n"
            "• 鼠标拖动: 平移视图\n"
            "• 右键拖动: 框选放大\n"
            "• 点击上方按钮还原初始视图"
        )
        view_instructions.setStyleSheet("color: #999999; font-size: 10pt;")
        view_layout.addWidget(view_instructions)
        
        view_group.setLayout(view_layout)
        inner_layout.addWidget(view_group)
        
        # 数据更新频率
        freq_group = QGroupBox("更新设置")
        freq_layout = QVBoxLayout()
        
        freq_sub_layout = QHBoxLayout()
        freq_sub_layout.addWidget(QLabel("更新频率:"))
        self.freq_combo = QComboBox()
        self.freq_combo.addItems(["1 Hz", "5 Hz", "10 Hz", "20 Hz", "50 Hz"])
        self.freq_combo.setCurrentText("5 Hz")
        self.freq_combo.currentTextChanged.connect(self.update_timer_interval)
        freq_sub_layout.addWidget(self.freq_combo)
        freq_layout.addLayout(freq_sub_layout)
        
        freq_group.setLayout(freq_layout)
        inner_layout.addWidget(freq_group)
        
        # 颜色映射选择
        cmap_group = QGroupBox("显示设置")
        cmap_layout = QVBoxLayout()
        
        cmap_sub_layout = QHBoxLayout()
        cmap_sub_layout.addWidget(QLabel("颜色方案:"))
        self.cmap_combo = QComboBox()
        available_colormaps = self.get_available_colormaps()
        self.cmap_combo.addItems(available_colormaps)
        self.cmap_combo.setCurrentText("viridis")
        self.cmap_combo.currentTextChanged.connect(self.on_colormap_changed)
        cmap_sub_layout.addWidget(self.cmap_combo)
        cmap_layout.addLayout(cmap_sub_layout)
        
        cmap_group.setLayout(cmap_layout)
        inner_layout.addWidget(cmap_group)
        
        # 传感器筛选
        filter_group = QGroupBox("筛选设置")
        filter_layout = QVBoxLayout()
        
        self.filter_check = QCheckBox("仅显示异常传感器")
        self.filter_check.stateChanged.connect(self.update_visualization)
        filter_layout.addWidget(self.filter_check)
        
        radial_threshold_layout = QHBoxLayout()
        radial_threshold_layout.addWidget(QLabel("径向阈值:"))
        self.radial_threshold_slider = QSlider(Qt.Horizontal)
        self.radial_threshold_slider.setRange(0, 100)
        self.radial_threshold_slider.setValue(80)
        self.radial_threshold_slider.valueChanged.connect(self.update_visualization)
        radial_threshold_layout.addWidget(self.radial_threshold_slider)
        self.radial_threshold_label = QLabel("80")
        radial_threshold_layout.addWidget(self.radial_threshold_label)
        filter_layout.addLayout(radial_threshold_layout)

        axial_threshold_layout = QHBoxLayout()
        axial_threshold_layout.addWidget(QLabel("轴向阈值:"))
        self.axial_threshold_slider = QSlider(Qt.Horizontal)
        self.axial_threshold_slider.setRange(0, 50)
        self.axial_threshold_slider.setValue(20)
        self.axial_threshold_slider.valueChanged.connect(self.update_visualization)
        axial_threshold_layout.addWidget(self.axial_threshold_slider)
        self.axial_threshold_label = QLabel("20")
        axial_threshold_layout.addWidget(self.axial_threshold_label)
        filter_layout.addLayout(axial_threshold_layout)

        mir_sub_layout = QGridLayout()
        mir_sub_layout.addWidget(QLabel("要显示的子镜:"), 0, 0, 1, 3)
        for mir_idx in range(self.mirror_count):
            self.mir_check[mir_idx] = QCheckBox(f"子镜{mir_idx+1}")
            self.mir_check[mir_idx].stateChanged.connect(self.update_visualization)
            mir_sub_layout.addWidget(self.mir_check[mir_idx], mir_idx // 3 + 1, mir_idx % 3)
        filter_layout.addLayout(mir_sub_layout)

        mir_loop_control_layout = QGridLayout()
        mir_loop_control_layout.addWidget(QLabel("要闭环控制的子镜:"), 0, 0, 1, 3)
        for mir_idx in range(self.mirror_count):
            self.mir_loop_control_check[mir_idx] = QCheckBox(f"子镜{mir_idx+1}")
            self.mir_loop_control_check[mir_idx].stateChanged.connect(self.update_visualization)
            mir_loop_control_layout.addWidget(self.mir_loop_control_check[mir_idx], mir_idx // 3 + 1, mir_idx % 3)
        filter_layout.addLayout(mir_loop_control_layout)

    
        filter_group.setLayout(filter_layout)
        inner_layout.addWidget(filter_group)
        
        # 全局数据统计
        global_stats_group = QGroupBox("全局数据统计")
        global_stats_layout = QVBoxLayout()
        self.min_label = QLabel("最小值: --")
        self.max_label = QLabel("最大值: --")
        self.avg_label = QLabel("平均值: --")
        self.std_label = QLabel("标准差: --")
        
        global_stats_layout.addWidget(self.min_label)
        global_stats_layout.addWidget(self.max_label)
        global_stats_layout.addWidget(self.avg_label)
        global_stats_layout.addWidget(self.std_label)
        
        global_stats_group.setLayout(global_stats_layout)
        inner_layout.addWidget(global_stats_group)
        
        # 分子镜数据统计（现在只有6个子镜）
        mirror_stats_group = QGroupBox("分子镜数据统计")
        mirror_stats_scroll = QScrollArea()
        mirror_stats_scroll.setWidgetResizable(True)
        mirror_stats_scroll.setMinimumHeight(200)
        mirror_stats_scroll.setMaximumHeight(500)
        
        mirror_stats_widget = QWidget()
        mirror_stats_layout = QVBoxLayout(mirror_stats_widget)
        
        self.mirror_stats_labels = []
        for i in range(self.mirror_count):  # 只有6个边缘子镜有传感器
            mirror_group = QGroupBox(f"边缘子镜{i+1}")  # 从镜1开始
            mirror_group_layout = QVBoxLayout()
            
            min_label = QLabel("最小值: --")
            max_label = QLabel("最大值: --")
            avg_label = QLabel("平均值: --")
            std_label = QLabel("标准差: --")
            
            mirror_group_layout.addWidget(min_label)
            mirror_group_layout.addWidget(max_label)
            mirror_group_layout.addWidget(avg_label)
            mirror_group_layout.addWidget(std_label)
            
            mirror_group.setLayout(mirror_group_layout)
            mirror_stats_layout.addWidget(mirror_group)
            
            self.mirror_stats_labels.append({
                'min': min_label,
                'max': max_label,
                'avg': avg_label,
                'std': std_label
            })
        
        mirror_stats_layout.addStretch()
        mirror_stats_widget.setLayout(mirror_stats_layout)
        mirror_stats_scroll.setWidget(mirror_stats_widget)
        mirror_stats_group_layout = QVBoxLayout()
        mirror_stats_group_layout.addWidget(mirror_stats_scroll)
        mirror_stats_group.setLayout(mirror_stats_group_layout)
        inner_layout.addWidget(mirror_stats_group)
        
        response_function_group = QGroupBox("系统响应")
        response_function_layout = QVBoxLayout()
        self.test_matrix_btn = QPushButton("系统响应矩阵")
        self.test_matrix_btn.clicked.connect(self.response_function_matrix)
        response_function_layout.addWidget(self.test_matrix_btn)
        response_function_group.setLayout(response_function_layout)
        inner_layout.addWidget(response_function_group)

        simulation_group = QGroupBox("模拟操作")
        simulation_layout = QVBoxLayout()
        self.start_btn = QPushButton("开始模拟")
        self.start_btn.clicked.connect(self.start_simulation)
        simulation_layout.addWidget(self.start_btn)
        
        self.stop_btn = QPushButton("暂停模拟")
        self.stop_btn.clicked.connect(self.stop_simulation)
        self.stop_btn.setEnabled(False)
        simulation_layout.addWidget(self.stop_btn)
        simulation_group.setLayout(simulation_layout)
        inner_layout.addWidget(simulation_group)

        data_management_group = QGroupBox("数据管理")
        data_management_layout = QVBoxLayout()
        self.reset_btn = QPushButton("重置数据")
        self.reset_btn.clicked.connect(self.reset_data)
        data_management_layout.addWidget(self.reset_btn)

        self.export_btn = QPushButton("导出数据")
        self.export_btn.clicked.connect(self.export_data)
        data_management_layout.addWidget(self.export_btn)
        data_management_group.setLayout(data_management_layout)
        inner_layout.addWidget(data_management_group)       
         

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)      # 关键：让内部 widget 宽度跟随
        scroll.setWidget(inner_widget)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # 不需要横向滚动条
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        layout.addWidget(scroll)
        
        # layout.addStretch()
        return panel
    
    def create_h_line(self):
        """创建水平分隔线"""
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("background-color: #666;")
        return line
    
    def on_colormap_changed(self):
        """颜色映射改变时的处理"""
        if not self.cmap_combo:
            return
            
        cmap_name = self.cmap_combo.currentText()

        if cmap_name in ['viridis', 'plasma', 'inferno']:
            self.current_colormap = pg.colormap.get(cmap_name)
        else:
            self.current_colormap = pg.colormap.get('viridis')
            self.cmap_combo.setCurrentText('viridis')
        self.lut = self.current_colormap.getLookupTable(nPts=256, alpha=True)  # 获取LUT表
        self.update_colorbar()
        self.update_visualization()
    
    def update_timer_interval(self):
        """更新定时器间隔"""
        freq_text = self.freq_combo.currentText()
        self.freq = int(freq_text.split()[0])
        
        if self.freq > 0:
            interval = int(1000 / freq)       # 间隔时间: 1000 / freq(ms)
            self.timer.setInterval(interval)  # 设置定时器触发间隔
    
    def update_simulation_data(self):
        """更新模拟数据"""
        for i in range(25):
            change = np.random.normal(0, 1.5)
            for (i, j), val in np.ndenumerate(self.sensor_data):
                self.sensor_data[i][j] = val + change

    def update_visualization(self):
        """更新可视化"""
        if self.cmap_combo is None:
            return
        
        self.radial_threshold = 80
        if self.radial_threshold_slider:
            self.radial_threshold = self.radial_threshold_slider.value()
            if self.radial_threshold_label:
                self.radial_threshold_label.setText(str(self.radial_threshold))
        self.axial_threshold = 20
        if self.axial_threshold_slider:
            self.axial_threshold = self.axial_threshold_slider.value()
            if self.axial_threshold_label:
                self.axial_threshold_label.setText(str(self.axial_threshold))
        
        self.is_check_over_limit_sensor = False
        if self.filter_check:  # 超限传感器的复选框是否创建成功
            self.is_check_over_limit_sensor = self.filter_check.isChecked()

        for mir_idx in range(self.mirror_count):
            if self.mir_check[mir_idx]:
                self.mir_enabled[mir_idx] = self.mir_check[mir_idx].isChecked()
                self.mirror_visible[mir_idx] = self.mir_enabled[mir_idx]
            if self.mir_loop_control_check[mir_idx]:
                self.mir_loop_control_enabled[mir_idx] = self.mir_loop_control_check[mir_idx].isChecked() and self.mir_enabled[mir_idx]  # 仅当子镜被选中时，才允许该子镜的所有传感器参与闭环控制

    def initialize_scatter_textItem(self):
        """初始化传感器数值文本项"""
        self.sensor_reading_items = np.empty((self.mirror_count, self.actuators_per_mirror), dtype=object)          # 用于显示传感器数值的文本项
        self.change_val_items = np.empty((self.mirror_count, self.actuators_per_mirror), dtype=object)              # 用于显示差值的文本项
        self.motor_id_items = np.empty((self.mirror_count, self.actuators_per_mirror), dtype=object)                # 用于显示电机编号的文本项
        self.radial_mask = np.array([j != 0 and j % 2 == 0 for j in range(25)])                                     # 径向促动器mask
        self.is_over_limit = np.full((self.mirror_count, self.actuators_per_mirror), False, dtype=bool)             # 各个促动器是否超限
        self.motor_status_colors = np.empty((self.mirror_count, self.actuators_per_mirror), dtype=object)           # 电机状态点的颜色
        self.sensor_position_colors = np.empty((self.mirror_count, self.actuators_per_mirror, 4), dtype=np.uint8)   # 不同传感器示数对应不同的颜色
        self.normalized = np.empty_like(self.sensor_data, dtype=float)  # 归一化数组，形状 (6,25)
        sensor_positions = self.sensor_positions.reshape(-1, 2)         # 展平为150 x 2的形状
        self.Spoints = self.sensor_position_points.points()
        self.Mpoints = self.motor_status_points.points()

        for idx, (x, y) in enumerate(sensor_positions):
            i, j = idx // self.actuators_per_mirror, idx % self.actuators_per_mirror   # i表示镜子id, j表示传感器相对该子镜的编号, i*25+j就是传感器的物理位置，对应文件setting/Actuator_Mapping.csv中的actuator_id
            motor_status_point_data = self.motor_status_points.data
            motor_status_point_data['x'][idx] = x + 0.05
           
            value = self.sensor_data[i, j]  # 获取对应的传感器数值
            sensor_reading_item = pg.TextItem(f"{value:.1f}", anchor=(0.5, 0))
            sensor_reading_item.setPos(x, y-0.02)
            sensor_reading_item.setColor('#ffffff')
            sensor_reading_item.setFont(QFont('Arial', 8, QFont.Bold))
            sensor_reading_item.setVisible(False)

            motor_id = self.mirror._axis_idx[i, j]  # 获取对应的电机编号
            motor_id_item = pg.TextItem(f"{motor_id}", anchor=(0.5, 0.5))
            motor_id_item.setPos(x+0.05, y)
            motor_id_item.setColor('#000000')
            motor_id_item.setFont(QFont('Arial', 7, QFont.Bold))

            change_val = self.change_val[i,j]  # 获取对应的差值
            change_val_item = pg.TextItem(f"△={change_val:.1f}", anchor=(0.5, 1))
            change_val_item.setPos(x, y+0.02)
            change_val_item.setColor('#ffffff')
            change_val_item.setFont(QFont('Arial', 7.5, QFont.Bold))
            change_val_item.setVisible(False)

            phy_id = Actuator2Pon_Map[i+1][j]  # 促动器编号(从1开始显示)
            actuator_id_item = pg.TextItem(f"{phy_id}", anchor=(0.5, 0.5))
            actuator_id_item.setPos(x, y)
            actuator_id_item.setColor('#ffff00')
            actuator_id_item.setFont(QFont('Arial', 7, QFont.Bold))

            self.main_plot.addItem(actuator_id_item)
            self.main_plot.addItem(sensor_reading_item)
            self.main_plot.addItem(change_val_item)
            self.main_plot.addItem(motor_id_item)

            self.sensor_reading_items[i, j] = sensor_reading_item
            self.change_val_items[i, j] = change_val_item
            self.motor_id_items[i, j] = motor_id_item
        self.sensor_position_points.setPointsVisible(False)
        self.motor_status_points.setPointsVisible(False)
    
    def get_sensor_position_point_color(self):
        self.nan_mask = np.isnan(self.sensor_data)             

        self.normalized[:, self.radial_mask]  = (self.radial_sensor_data  + 100) / 200
        self.normalized[:, ~self.radial_mask] = (self.axial_sensor_data + 20)  / 40
        self.normalized = np.nan_to_num(self.normalized, nan=0.0)                  # 用 0 替换 NaN，防止 astype 转换报错或产生随机值
        self.normalized = np.clip(self.normalized, 0.0, 1.0, out=self.normalized)  # 裁剪到 [0,1] 防止越界（mapToQColor 对越界值行为不确定）

        index = (self.normalized * 255 ).astype(np.uint8)
        self.sensor_position_colors[:] = self.lut[index]
       
        self.sensor_position_colors[self.nan_mask] = [128, 128, 128, 255]  # NaN 处置灰

    def get_motor_status_color(self):
        self.motor_status_colors[self.motor_status] = self.motor_status_green   # True (电机正常)  → 绿 [0, 255, 0, 255]
        self.motor_status_colors[~self.motor_status] = self.motor_status_red    # False (电机故障) → 红 [255, 0, 0, 255]

    def get_actuator_visible(self):
        self.radial_sensor_data = self.sensor_data[:, self.radial_mask]  # 径向传感器数据
        self.axial_sensor_data = self.sensor_data[:, ~self.radial_mask]  # 轴向传感器数据
        self.is_over_limit[:, self.radial_mask] = ~((-self.radial_threshold < self.radial_sensor_data) & (self.radial_sensor_data < self.radial_threshold))
        self.is_over_limit[:, ~self.radial_mask] = ~((-self.axial_threshold < self.axial_sensor_data) & (self.axial_sensor_data < self.axial_threshold)) 
        self.actuator_visible = (not self.is_check_over_limit_sensor) | self.is_over_limit  # 未勾选异常筛选键，全显示；勾选了就只显示异常的
        self.actuator_visible &= self.mirror_visible

    def get_latest_status(self):
        self.sensor_data = self.mirror.Force
        self.motor_status = self.mirror.motors_status
        self.change_val = self.mirror.change_va
        self.mirror.is_loop_control_enabled[:] = self.mir_loop_control_enabled[:, None]  # 仅当子镜被选中时，才允许该子镜的所有传感器参与闭环控制
        self.update_global_statistics()
        self.update_mirror_statistics()
       
        self.get_actuator_visible()
        self.get_sensor_position_point_color()
        self.get_motor_status_color()
    
    async def is_loop_control(self):
        while True:
            for mirror_id in range(self.mirror_count):
                if not self.mir_loop_control_check[mirror_id].isChecked():
                    if self.mirror.Controllers[mirror_id].is_connected:
                        try:
                            ok, raw = await self.mirror.Controllers[mirror_id].exec_command("#1..25k")
                        except asyncio.CancelledError:
                            raise                                  # 取消必须传播，不吞
                        except Exception as err:                   # 兜底，防止 gather 被单个异常炸掉
                            self.logger.warning("ctrl %s exec '#1..25k' raised: %r", mirror_id, err)
            await asyncio.sleep(60)  # 1分钟检查一次闭环控制是否选中
    
    async def update_displayer(self):
        while True:
            self.get_latest_status()

            for mirror_id in range(self.mirror_count):
                for sensor_id in range(self.actuators_per_mirror):
                    sensor_reading_item = self.sensor_reading_items[mirror_id, sensor_id]
                    value = self.sensor_data[mirror_id, sensor_id]    # 传感器示数
                    sensor_reading_item.setText(f"{value:.2f}")

                    change_val_item = self.change_val_items[mirror_id, sensor_id]
                    change_val = self.change_val[mirror_id, sensor_id] # 差值
                    change_val_item.setText(f"△={change_val:.1f}")

                    motor_id_item = self.motor_id_items[mirror_id, sensor_id] 
                    motor_id_item.setColor('#000000' if self.motor_status[mirror_id, sensor_id] else '#ffffff')  # 电机状态：绿色正常，红色故障

                    visible = self.actuator_visible[mirror_id, sensor_id]
                    sensor_reading_item.setVisible(visible)
                    change_val_item.setVisible(visible)
                    motor_id_item.setVisible(visible)
            self.sensor_position_points.setPointsVisible(self.actuator_visible.ravel().tolist())
            self.sensor_position_points.setBrush(self.sensor_position_colors.reshape(-1, 4).tolist())
            self.motor_status_points.setPointsVisible(self.actuator_visible.ravel().tolist())
            self.motor_status_points.setBrush(self.motor_status_colors.ravel().tolist())
            await asyncio.sleep(0.1)

    def update_global_statistics(self):
        """更新全局统计数据"""
        if len(self.sensor_data) > 0 and self.min_label:
            self.min_label.setText(f"最小值: {self.sensor_data.min():.2f}")
            self.max_label.setText(f"最大值: {self.sensor_data.max():.2f}")
            self.avg_label.setText(f"平均值: {self.sensor_data.mean():.2f}")
            self.std_label.setText(f"标准差: {self.sensor_data.std():.2f}")
    
    def update_mirror_statistics(self):
        """更新分子镜统计数据"""
        if not self.mirror_stats_labels:
            return
        
        for mirror_idx in range(self.mirror_count):  # 只有6个边缘子镜
            mirror_data = self.sensor_data[mirror_idx, :]
            
            if len(mirror_data) > 0:
                min_val = mirror_data.min()
                max_val = mirror_data.max()
                avg_val = mirror_data.mean()
                std_val = mirror_data.std()
                
                labels = self.mirror_stats_labels[mirror_idx]
                labels['min'].setText(f"最小值: {min_val:.2f}")
                labels['max'].setText(f"最大值: {max_val:.2f}")
                labels['avg'].setText(f"平均值: {avg_val:.2f}")
                labels['std'].setText(f"标准差: {std_val:.2f}")
    
    def start_simulation(self):
        """开始模拟"""
        self.timer.start()
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
    
    def stop_simulation(self):
        """停止模拟"""
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
    
    def reset_data(self):
        """重置数据"""
        self.sensor_data = np.zeros(shape=(self.mirror_count, self.actuators_per_mirror))
        self.update_visualization()
    
    def export_data(self):
        """导出数据"""
        filename, _ = QFileDialog.getSaveFileName(
            self, "导出数据", "sensor_data.csv", "CSV Files (*.csv);;All Files (*)"
        )
        
        if filename:
            try:
                import csv
                with open(filename, 'w', newline='') as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(['传感器ID', '子镜编号', 'X坐标(米)', 'Y坐标(米)', '数值', '状态'])
                    
                    sensor_positions = self.sensor_positions.reshape(-1, 2)  # 展平为150 x 2的形状
                    for idx, (x, y) in enumerate(sensor_positions):
                        i, j = idx // self.actuators_per_mirror, idx % self.actuators_per_mirror   # i表示镜子id,j表示传感器相对该子镜的编号， i*25+j就是传感器的物理位置，对应文件setting/Actuator_Mapping.csv中的actuator_id（i = actuator_id）
                        value = self.sensor_data[i, j]
                        if j%25 !=0 and j%25%2 == 0:  # 内圈(径向传感器)
                            threshold = self.radial_threshold_slider.value() if self.radial_threshold_slider else 80
                        else:
                            threshold = self.axial_threshold_slider.value() if self.axial_threshold_slider else 20
                        status = "正常" if value <= threshold else "异常"
                        writer.writerow([idx, 0, f"{x:.3f}", f"{y:.3f}", f"{value:.3f}", status])
                
                QMessageBox.information(self, "成功", f"150个传感器数据已导出到:\n{filename}")
            except Exception as e:
                QMessageBox.warning(self, "错误", f"导出失败: {str(e)}")

    def response_function_matrix(self):
        """系统响应矩阵"""
        if self.response_func_dialog is None:
            self.create_response_function_dialog()
        self.response_func_dialog.show()
        self.response_func_dialog.raise_()          # 提到最前面
        self.response_func_dialog.activateWindow()  # 激活窗口

    def create_response_function_dialog(self):
        self.response_func_dialog = QDialog(self)
        self.response_func_dialog.setWindowTitle("系统响应矩阵测试 - 力促动器选择")
        self.response_func_dialog.setModal(False)           # 非模态
        self.response_func_dialog.setMinimumWidth(1000)
        self.response_func_dialog.setMinimumHeight(600)

        # 注意：如果用户点右上角的 X 关闭弹窗，我们不能让它被销毁, 否则下次 show() 就会报错
        self.response_func_dialog.setAttribute(Qt.WA_DeleteOnClose, False)

        main_layout = QVBoxLayout(self.response_func_dialog)

        # 说明标签
        info_label = QLabel("请选择要激活的力促动器, 并输入增量的力值(N)")
        info_label.setStyleSheet("font-weight: bold; margin: 5px;")
        main_layout.addWidget(info_label)

        # 创建一个滚动区域，用于放置子镜分组
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        main_layout.addWidget(scroll)

        # 滚动区域内的容器
        container = QWidget()
        container_layout = QVBoxLayout(container)
        scroll.setWidget(container)

        # 为每个子镜创建分组框
        for mirror_idx in range(self.mirror_count):  # 只有6个边缘子镜有促动器
            start_idx = mirror_idx * self.actuators_per_mirror
            end_idx = start_idx + self.actuators_per_mirror
            actuator_indices = list(range(start_idx, end_idx))  # 物理位置的id=settings/Actuator_Mapping.csv文件中的actuator_id
            group_box = QGroupBox(f"子镜{mirror_idx+1}")
            group_layout = QVBoxLayout(group_box)

            # 促动器列表区域（网格布局）
            actuator_grid = QWidget()
            grid_layout = QGridLayout(actuator_grid)
            for i, act_idx in enumerate(actuator_indices):
                act_idx = act_idx % 25
                phy_id = Actuator2Pon_Map[mirror_idx+1][act_idx]   # 子镜编号从1开始显示[phy_id: 物理编号]
                act_name = f"促动器{phy_id}"            # 表示该子镜内的促动器编号（0~24）[act_idx: 逻辑编号]
                if act_idx == 0 or act_idx % 2:  # 轴向促动器
                    act = QCheckBox(f"{act_name}")
                    self.check_act[mirror_idx][i] = act
                    force_edit = QLineEdit()
                    force_edit.setValidator(QDoubleValidator())       # 只允许数字
                    self.force_edit[mirror_idx][i] = force_edit
                    response_fun_group_box = QGroupBox(f"F{phy_id}")
                    response_fun_layout = QGridLayout(response_fun_group_box)
                    response_fun_layout.addWidget(act, 0, 0)
                    response_fun_layout.addWidget(force_edit, 0, 1)
                    row = (int(phy_id) - 1) // 8
                    col = (int(phy_id) - 1) % 8
                    grid_layout.addWidget(response_fun_group_box, row, col) 
                if act_idx % 2 == 0 and 0 < act_idx < 14:  # 内圈径向促动器(偶数)
                    act = QCheckBox(f"{act_name}")
                    self.check_act[mirror_idx][i] = act
                    force_edit = QLineEdit()
                    force_edit.setValidator(QDoubleValidator())       # 只允许数字
                    self.force_edit[mirror_idx][i] = force_edit
                    sync_act_idx = act_idx + 12
                    sync_phy_id = Actuator2Pon_Map[mirror_idx+1][sync_act_idx]   # 子镜编号从1开始显示[phy_id: 物理编号]
                    sync_act_name = f"促动器{sync_phy_id}"        # 表示该子镜内的促动器编号（0~24）[act_idx: 逻辑编号]
                    sync_act = QCheckBox(f"{sync_act_name}")
                    self.check_act[mirror_idx][i+12] = sync_act
                    sync_force_edit = QLineEdit()
                    sync_force_edit.setValidator(QDoubleValidator())              # 只允许数字
                    self.force_edit[mirror_idx][i+12] = sync_force_edit
                    response_fun_group_box = QGroupBox(f"F{sync_phy_id[0]}")
                    response_fun_layout = QGridLayout(response_fun_group_box)
                    response_fun_layout.addWidget(act, 0, 0)
                    response_fun_layout.addWidget(force_edit, 0, 1)
                    response_fun_layout.addWidget(sync_act, 1, 0)
                    response_fun_layout.addWidget(sync_force_edit, 1, 1)
                    row = (int(sync_phy_id[0]) - 1)// 8
                    col = (int(sync_phy_id[0]) - 1) % 8
                    grid_layout.addWidget(response_fun_group_box, row, col)
            # 联动：对应位置的两个径向促动器需要联动(内圈：200N，外圈：100N)
            for i in range(2, 14, 2):  # 内圈
                self.check_act[mirror_idx][i].toggled.connect(lambda checked, cb=self.check_act[mirror_idx][i+12]: self.sync_cb(checked, cb))
                self.check_act[mirror_idx][i+12].toggled.connect(lambda checked, cb=self.check_act[mirror_idx][i]: self.sync_cb(checked, cb))

            group_layout.addWidget(actuator_grid)
            group_box.setLayout(group_layout)
            container_layout.addWidget(group_box)

        container_layout.addStretch()

        # 下方控制区
        self.control_layout = QGridLayout()
        main_layout.addLayout(self.control_layout)
        execute_btn = QPushButton("执行")
        execute_btn.setStyleSheet("background-color: #4CAF50; color: white; padding: 5px;")
        self.control_layout.addWidget(QLabel("点击此选项将执行所有子镜促动器:"), 0, 0)
        self.control_layout.addWidget(execute_btn, 0, 1)

        # 连接按钮事件
        execute_btn.clicked.connect(lambda: self._test_matrix_execute())

    def sync_cb(self, checked, cb):
        cb.blockSignals(True)  # 暂停信号发射
        cb.setChecked(checked) # 修改状态
        cb.blockSignals(False) # 恢复信号发射

    def _test_matrix_execute(self):
        """执行测试：收集选中的促动器编号和目标力，并输出（可扩展为实际发送指令）"""
        def get_all_force_texts():
            """返回 (6,25) object 数组，元素为 str(None 槽位为 '')"""
            return np.vectorize(
                lambda w: "" if w is None else w.text().strip(),
                otypes=[object]
            )(self.force_edit)
        texts = get_all_force_texts()
        change_forces = np.full(texts.shape, 0.00, dtype=float)
        mask = texts != ""  # 只对非空做转换，避免 float('') 报错
        flat_t = texts[mask]
        flat_v = np.array([float(x) for x in flat_t], dtype=float)
        change_forces[mask] = flat_v
        MirrorsController.Target = MirrorsController.Target + change_forces
        self.info(f"change_forces = {change_forces},\n MirrorsController.Target = {MirrorsController.Target}")

        # 清空所有输入框内容
        for index, edit in np.ndenumerate(self.force_edit):
            if edit is not None:
                edit.clear()  # 清空 QLineEdit 的内容 


def palette_set(app):
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(53, 53, 53))
    palette.setColor(QPalette.WindowText, Qt.white)
    palette.setColor(QPalette.Base, QColor(25, 25, 25))
    palette.setColor(QPalette.AlternateBase, QColor(53, 53, 53))
    palette.setColor(QPalette.ToolTipBase, Qt.white)
    palette.setColor(QPalette.ToolTipText, Qt.white)
    palette.setColor(QPalette.Text, Qt.white)
    palette.setColor(QPalette.Button, QColor(53, 53, 53))
    palette.setColor(QPalette.ButtonText, Qt.white)
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
    palette.setColor(QPalette.HighlightedText, Qt.white)
    app.setPalette(palette)

def monitor():
    import os
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"  #  告诉 Qt 启用自动缩放（必须在创建 QApplication 之前设置）
    from qasync import QEventLoop, asyncSlot
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei"))
    app.setQuitOnLastWindowClosed(False)      #关键：关窗不自动停 loop
    with QEventLoop(app) as loop:
        asyncio.set_event_loop(loop)
        palette_set(app)
        window = HexagonSensorVisualizer()
        window.show()
        async def main():
            close_future = asyncio.get_running_loop().create_future()
            def on_sigint():
                if not close_future.done():
                    close_future.set_result(None)
            try:
                loop.add_signal_handler(signal.SIGINT, on_sigint)
            except (NotImplementedError, RuntimeError):
                pass    # Windows 等平台不支持，退回到 KeyboardInterrupt
            window.set_close_future(close_future)
            monitor_task = asyncio.create_task(window.monitor_task())
            try:
                await close_future     # 关窗时唤醒
            except Exception as e:
                traceback.print_exc()  # 打印完整堆栈
                print(f"出现异常, e = {str(e)}")
            finally:
                monitor_task.cancel()
                await asyncio.gather(monitor_task, return_exceptions=True)
                print(f"monitor_task is cancelled?: {monitor_task.cancelled()}")
                try:
                    await window.mirror.close()
                except Exception as e:
                    traceback.print_exc()  # 打印完整堆栈
                    print(f"出现异常, e = {str(e)}")
        try:
            loop.run_until_complete(main())
        except KeyboardInterrupt:
            print(f"用户中断程序")

if __name__ == "__main__":
    try:
        monitor()
    except Exception:
        traceback.print_exc()