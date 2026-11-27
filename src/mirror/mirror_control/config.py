


MIRRORS_COUNT = 6
ACTUATORS_PER_MIRROR = 25
TOTAL_ACTUATORS = ACTUATORS_PER_MIRROR * MIRRORS_COUNT  # 力促动器总数量


AMPLIFIER_COUNT = 19
SENSORS_PER_AMP = 8
CAPACITY_SENSORS = SENSORS_PER_AMP * AMPLIFIER_COUNT    # 放大器总接口数(不是实际用了多少个接口)

BYTES_PER_FLOAT = 8
AMP_DATA_BYTES = BYTES_PER_FLOAT * SENSORS_PER_AMP          # 单个放大器数据连续共享内存区大小
AMP_TIMESTAMP_BYTES = BYTES_PER_FLOAT * SENSORS_PER_AMP     # 单个放大器时间戳连续共享内存区大小
DATA_BUFF_BYTES = BYTES_PER_FLOAT * CAPACITY_SENSORS        # 全部放大器数据连续共享内存区大小，也是时间戳区的起点
TIMESTAMP_BUFF_BYTES = BYTES_PER_FLOAT * CAPACITY_SENSORS   # 全部放大器数据连续共享内存区大小，也是时间戳区的起点
TOTAL_BUFF_BYTES = DATA_BUFF_BYTES + TIMESTAMP_BUFF_BYTES

SHM_NAME = "QUEST_Mirrors_Control"


DEFAULT_CTRL_IPS = [f"192.168.0.{200+i}" for i in range(2)]
# DEFAULT_AMP_PORTS = [f"/dev/ttyr{i:02d}" for i in range(19)]      # 进口放大器
DEFAULT_AMP_PORTS = [f"192.168.0.{i}" for i in range(104, 107, 1)]  # 国产放大器



FORCE_100_UPPER = 100
FORCE_100_LOWER = -100
FORCE_200_UPPER = 200
FORCE_200_LOWER = -200
MOTOR_STEPS_LIMIT = 5000

FORCE_TIMEOUT = 2.0


outer2inner_Map = {     # 外环驱动器编号(轴向): 内环驱动器编号(径向)
    "16": "6a",   "19": "6b",    
    "10": "3a",   "13": "3b",
    "15": "5a",   "18": "5b",
    "9":  "2a",   "12": "2b",
    "14": "4a",   "17": "4b",
    "8":  "1a",   "11": "1b",
}

Actuator2Pon_Map = {
    1: {    # 1号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "11",                 3:  "16",                 5:  "10",                 7:  "15",                 9:  "9",                  11:  "14",                 13:  "8",                 15:  "19",                 17:  "13",                 19: "18",                  21: "12",                  23: "17",                    # outer
        2: outer2inner_Map["11"], 4: outer2inner_Map["16"], 6: outer2inner_Map["10"], 8: outer2inner_Map["15"], 10: outer2inner_Map["9"], 12: outer2inner_Map["14"], 14: outer2inner_Map["8"], 16: outer2inner_Map["19"], 18: outer2inner_Map["13"], 20: outer2inner_Map["18"], 22: outer2inner_Map["12"], 24: outer2inner_Map["17"]    # inner
    },
    2: {    # 2号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "10",                 3:  "15",                 5:  "9",                 7:  "14",                 9:  "8",                  11:  "19",                 13:  "13",                 15:  "18",                 17:  "12",                 19: "17",                  21: "11",                  23: "16",                    # outer
        2: outer2inner_Map["10"], 4: outer2inner_Map["15"], 6: outer2inner_Map["9"], 8: outer2inner_Map["14"], 10: outer2inner_Map["8"], 12: outer2inner_Map["19"], 14: outer2inner_Map["13"], 16: outer2inner_Map["18"], 18: outer2inner_Map["12"], 20: outer2inner_Map["17"], 22: outer2inner_Map["11"], 24: outer2inner_Map["16"]    # inner
    },
    3: {    # 3号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "9",                 3:  "14",                 5:  "8",                 7:  "19",                 9:  "13",                  11:  "18",                 13:  "12",                 15:  "17",                 17:  "11",                 19: "16",                  21: "10",                  23: "15",                    # outer
        2: outer2inner_Map["9"], 4: outer2inner_Map["14"], 6: outer2inner_Map["8"], 8: outer2inner_Map["19"], 10: outer2inner_Map["13"], 12: outer2inner_Map["18"], 14: outer2inner_Map["12"], 16: outer2inner_Map["17"], 18: outer2inner_Map["11"], 20: outer2inner_Map["16"], 22: outer2inner_Map["10"], 24: outer2inner_Map["15"]    # inner
    },
    4: {    # 4号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "8",                 3:  "19",                 5:  "13",                 7:  "18",                 9:  "12",                  11:  "17",                 13:  "11",                 15:  "16",                 17:  "10",                 19: "15",                  21: "9",                  23: "14",                    # outer
        2: outer2inner_Map["8"], 4: outer2inner_Map["19"], 6: outer2inner_Map["13"], 8: outer2inner_Map["18"], 10: outer2inner_Map["12"], 12: outer2inner_Map["17"], 14: outer2inner_Map["11"], 16: outer2inner_Map["16"], 18: outer2inner_Map["10"], 20: outer2inner_Map["15"], 22: outer2inner_Map["9"], 24: outer2inner_Map["14"]    # inner
    },
    5: {    # 5号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "13",                 3:  "18",                 5:  "12",                 7:  "17",                 9:  "11",                  11:  "16",                 13:  "10",                 15:  "15",                 17:  "9",                 19: "14",                  21: "8",                  23: "19",                    # outer
        2: outer2inner_Map["13"], 4: outer2inner_Map["18"], 6: outer2inner_Map["12"], 8: outer2inner_Map["17"], 10: outer2inner_Map["11"], 12: outer2inner_Map["16"], 14: outer2inner_Map["10"], 16: outer2inner_Map["15"], 18: outer2inner_Map["9"], 20: outer2inner_Map["14"], 22: outer2inner_Map["8"], 24: outer2inner_Map["19"]    # inner
    },
    6: {    # 6号边缘子镜：逻辑驱动器编号到物理位置编号的映射
        0:  "7",  # 中心
        1:  "12",                 3:  "17",                 5:  "11",                 7:  "16",                 9:  "10",                  11:  "15",                 13:  "9",                 15:  "14",                 17:  "8",                 19: "19",                  21: "13",                  23: "18",                    # outer
        2: outer2inner_Map["12"], 4: outer2inner_Map["17"], 6: outer2inner_Map["11"], 8: outer2inner_Map["16"], 10: outer2inner_Map["10"], 12: outer2inner_Map["15"], 14: outer2inner_Map["9"], 16: outer2inner_Map["14"], 18: outer2inner_Map["8"], 20: outer2inner_Map["19"], 22: outer2inner_Map["13"], 24: outer2inner_Map["18"]    # inner
    }
}


# 响函



