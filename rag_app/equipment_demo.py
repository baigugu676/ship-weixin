"""Reproducible demonstration records. All values are fictional and explicitly labeled."""

from datetime import datetime, timedelta


DEMO_QUESTIONS = [
    "D16 主机有哪些常见故障？",
    "D8 发动机海水泵常见问题有哪些？",
    "PC2-6 遥控系统气源故障怎么处理？",
    "GCJB-24 监测报警系统有哪些常见故障？",
    "哪个系统故障条数最多？",
    "主机系统有哪些常见故障？",
    "液压系统压力上不去该怎么处理？",
    "电气系统里 critical 等级的问题有哪些？",
    "最近30天各设备报警次数",
    "最近一个月哪个设备报警最多？",
]

# 型号别名：用户嘴里的叫法和表里的标准型号对不上，检索前先归一到标准型号。
# 每张表里的 model 列就是这里的 key。
MODEL_ALIASES = {
    "D8": ["D8", "D8 MH", "D8 MG", "沃尔沃D8", "Volvo D8", "D8发动机", "D8 发动机"],
    "D16": ["D16", "D16 MH", "D16 MG", "沃尔沃D16", "Volvo D16", "D16发动机", "D16 发动机"],
    "PC2-6": ["PC2-6", "PC2", "CDQY2A-PC2-6", "CDQY2A", "PC2-6型", "陕柴PC2-6", "电气遥控系统"],
    "GCJB-24": ["GCJB-24", "GCJB0-5", "GCJB", "总线制监测报警", "总线制监测报警系统"],
    "GCWJ-01": ["GCWJ-01", "GCWJ", "微机监测报警", "机舱微机监测报警系统"],
    "WAS-01": ["WAS-01", "GC WAS-01", "BNWAS", "值班报警", "驾驶室船舶值班报警系统"],
    "JCU-01": ["JCU-01", "延伸检测单元", "智能延伸检测单元", "柴油机智能延伸检测单元"],
    "通用": ["通用", "常规"],
}

# 每个分系统的配件型号知识：按 (部件, 标准型号, 起始年, 结束年, 典型问题, 故障码, 等级,
# 可能原因, 处置措施, 备件, 检修间隔h, 参考次数, 资料出处) 组织。
# 这些行是"型号知识库"：一台船装不装都成立，问的时候报型号即可查。
SYSTEM_KNOWLEDGE = {
    "sys_host": [
        ("缸头", "D16", 2008, 2015, "排气温度偏高、缸头垫片渗水", "HOST-EXH-TEMP-HIGH", "major",
         "喷油提前角偏差或缸头水道结垢", "检查喷油定时、清洗水道、必要时更换缸头垫片", "缸头垫片", 6000, 3, "D16 维护保养手册"),
        ("活塞环", "D16", 2012, 2020, "曲轴箱窜气量增大、滑油耗上升", "HOST-BLOWBY", "major",
         "活塞环磨损或缸套拉缸", "测缸压与窜气量，超限更换活塞环组", "活塞环组", 8000, 2, "D16 维护保养手册"),
        ("曲轴主轴承", "D16", 2008, None, "滑油压力低、轴瓦异响", "HOST-BEARING-KNOCK", "critical",
         "轴瓦间隙过大或滑油变质", "测间隙、换瓦、换滑油", "主轴瓦", 12000, 1, "D16 维护保养手册"),
        ("喷油泵", "D8", 2015, None, "各缸排温不均、启动困难", "HOST-INJ-PUMP", "critical",
         "柱塞偶件磨损或出油阀卡滞", "上校泵台校验、更换柱塞偶件", "柱塞偶件", 4000, 5, "D8 操作手册"),
        ("增压器", "D16", 2010, None, "增压压力低、喘振、压气端窜滑油", "HOST-TURBO-SURGE", "major",
         "叶轮积碳、轴承磨损、空滤堵塞", "清洗叶轮、检查轴承间隙与空滤", "增压器轴承", 6000, 4, "机舱微机监测报警系统说明书"),
        ("调速器", "D8", 2014, None, "转速波动、负荷突变时游车", "HOST-GOV-HUNT", "minor",
         "调速弹簧疲劳、反馈杆松动", "校准调速器、紧固反馈机构", "调速弹簧", 8000, 2, "D8 操作手册"),
        ("安全停车电磁阀", "PC2-6", 2012, None, "紧急停车不动作、断油不彻底", "HOST-STOP-VALVE", "critical",
         "电磁阀线圈失效、气源压力不足", "测线圈电阻、核对气源压力、更换电磁阀", "停车电磁阀", 6000, 1, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("空气滤清器", "D8", 2018, None, "进气阻力大、冒黑烟", "HOST-AIR-FILTER", "minor",
         "滤芯积尘", "清洗或更换滤芯", "空滤芯", 500, 9, "D8 维护保养手册"),
    ],
    "sys_electric": [
        ("遥控控制单元 RCU", "PC2-6", 2010, None, "遥控指令不响应、转速不跟随", "ELE-RCU-FAIL", "critical",
         "控制单元供电波动、插接件氧化", "查 24V 供电与接地、清洁插接件、必要时更换板卡", "RCU 板卡", 6000, 2, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("遥控操纵器 MH", "PC2-6", 2010, None, "操纵杆无输出、档位跳变", "ELE-MH-DEVIATION", "major",
         "电位器磨损、零位漂移", "重新标定零位、更换电位器", "操纵器电位器", 4000, 3, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("显示控制板 ICP", "PC2-6", 2011, None, "参数显示缺划、报警灯不亮", "ELE-ICP-DISPLAY", "minor",
         "背光老化、排线松动", "紧固排线、更换背光或整板", "ICP 板", 8000, 1, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("车钟单元 ATE", "PC2-6", 2010, None, "车钟与主机实际档位不一致", "ELE-ATE-MISMATCH", "major",
         "车钟同步信号丢帧、线路干扰", "核对同步信号、检查屏蔽接地", "车钟同步模块", 6000, 2, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("主配电板汇流排", "通用", 2010, None, "母线温升过高、绝缘电阻下降", "ELE-BUS-TEMP", "critical",
         "接头松动氧化、舱室湿度大", "紧固并测温、干燥处理、测绝缘", "铜排接头", 3000, 2, "船舶电气系统检修规程"),
        ("电缆绝缘", "通用", 2005, None, "绝缘电阻低于 1MΩ、局部发热", "ELE-INSULATION", "major",
         "老化、受潮、机械损伤", "分段测绝缘、更换受损电缆", "船用电缆", 12000, 1, "船舶电气系统检修规程"),
        ("主开关断路器", "通用", 2010, None, "误跳闸、触头烧蚀", "ELE-BREAKER-TRIP", "major",
         "过流整定偏小、触头氧化", "校验整定值、打磨触头", "触头组件", 4000, 2, "船舶电气系统检修规程"),
        ("蓄电池组", "通用", 2019, None, "启动电压不足、充电电流偏大", "ELE-BATTERY", "major",
         "极板硫化、电解液不足", "补水、均衡充电或整组更换", "蓄电池", 2000, 4, "船舶电气系统检修规程"),
    ],
    "sys_hydraulic": [
        ("液压泵", "通用", 2013, None, "压力建立慢、噪声大", "HYD-PUMP-NOISE", "major",
         "柱塞磨损、吸油滤堵塞", "更换柱塞组、清洗吸油滤器", "柱塞组", 4000, 3, "液压系统使用说明书"),
        ("溢流阀", "通用", 2010, None, "系统压力偏高或无法保压", "HYD-RELIEF-STUCK", "critical",
         "阀芯卡滞、弹簧断裂", "拆检清洗、更换弹簧", "阀芯组件", 3000, 2, "液压系统使用说明书"),
        ("液压油缸", "通用", 2012, None, "爬行、内泄漏、速度不稳", "HYD-CYL-LEAK", "major",
         "密封圈老化、缸筒拉伤", "更换密封件、珩磨缸筒", "密封件套件", 5000, 3, "液压系统使用说明书"),
        ("蓄能器", "通用", 2011, None, "保压时间短、皮囊破裂", "HYD-ACC-N2", "major",
         "氮气预充压力低、皮囊老化", "补充氮气、更换皮囊", "皮囊", 6000, 2, "液压系统使用说明书"),
        ("伺服阀", "通用", 2016, None, "动作迟滞、零位漂移", "HYD-SERVO-DRIFT", "critical",
         "油液污染、阀芯磨损", "更换滤芯、清洗或更换伺服阀", "伺服阀", 6000, 1, "液压系统使用说明书"),
        ("液压油", "通用", None, None, "油温高、油液乳化", "HYD-OIL-EMULSION", "warning",
         "冷却器效率低、海水渗入", "换油、检查冷却器密封", "液压油", 2000, 5, "液压系统使用说明书"),
    ],
    "sys_steering": [
        ("舵机液压锁", "通用", 2012, None, "舵角保持不住、缓慢跑舵", "STR-LOCK-DRIFT", "critical",
         "锁阀内泄", "更换液压锁、复查密封", "液压锁", 6000, 1, "舵机使用说明书"),
        ("舵角反馈", "通用", 2010, None, "舵角指示与实际偏差大", "STR-FEEDBACK-OFF", "major",
         "电位器磨损、连杆松动", "校准零点、更换反馈电位器", "反馈电位器", 4000, 3, "舵机使用说明书"),
        ("转舵油缸", "通用", 2009, None, "转舵速度明显变慢", "STR-CYL-SLOW", "major",
         "内泄漏、油温过高", "更换密封、改善冷却", "密封件套件", 5000, 2, "舵机使用说明书"),
        ("自动舵", "通用", 2015, None, "偏航大、频繁报警", "STR-AUTOPILOT", "minor",
         "罗经信号异常、参数漂移", "核对罗经、重新整定参数", "无", 3000, 2, "舵机使用说明书"),
        ("应急操舵", "通用", 2005, None, "应急转换失败", "STR-EMERG-FAIL", "critical",
         "转换阀卡滞", "定期活动阀门、拆检清洗", "转换阀", 2000, 1, "舵机使用说明书"),
    ],
    "sys_pneumatic": [
        ("遥控气源装置", "PC2-6", 2012, None, "气源压力不足、失气自保动作", "PNE-RCU-AIR", "critical",
         "气源滤器堵塞、减压阀整定漂移", "更换滤芯、重新整定减压阀压力", "气源滤芯", 4000, 2, "CDQY2A-PC2-6型 船用主柴油机电气遥控系统说明书"),
        ("空压机", "通用", 2014, None, "排气温度高、压力建立慢", "PNE-COMP-TEMP", "major",
         "冷却器积垢、阀片磨损", "清洗冷却器、更换阀片", "阀片组", 4000, 4, "空压机使用说明书"),
        ("安全阀", "通用", 2010, None, "起跳压力偏低、持续漏气", "PNE-SAFETY-LEAK", "critical",
         "弹簧疲劳、密封面磨损", "重新整定、研磨密封面", "安全阀", 3000, 1, "空压机使用说明书"),
        ("空气干燥器", "通用", 2016, None, "管路积水、露点偏高", "PNE-DRYER-DEW", "warning",
         "干燥剂饱和", "更换干燥剂", "干燥剂", 2000, 3, "空压机使用说明书"),
        ("空气瓶", "通用", 2008, None, "压力下降快、排水含油", "PNE-BOTTLE", "major",
         "阀件泄漏、油水分离失效", "查漏、更换油水分离器滤芯", "分离器滤芯", 6000, 1, "空压机使用说明书"),
    ],
    "sys_cooling": [
        ("海水泵", "D8", 2012, None, "出口压力低、流量不足、水温高", "COOL-PUMP-PRESS", "major",
         "叶轮磨损、吸入滤网堵塞", "更换叶轮、清洗滤网", "叶轮", 4000, 5, "D8 维护保养手册"),
        ("海水泵", "D16", 2009, 2018, "泵体渗漏、轴承处异响", "COOL-PUMP-SEAL", "major",
         "轴封老化、轴承磨损", "更换轴封与轴承、检查泵轴", "轴封", 4000, 3, "D16 维护保养手册"),
        ("淡水泵", "D8", 2011, None, "冷却水温高", "COOL-FW-TEMP", "major",
         "泵轴封泄漏、皮带打滑", "更换轴封、调整皮带张力", "轴封", 4000, 3, "D8 维护保养手册"),
        ("板式热交换器", "通用", 2009, None, "换热效率下降、进出口温差大", "COOL-HEX-FOUL", "warning",
         "板片结垢、锌块耗尽", "化学清洗、更换锌块", "锌块", 6000, 4, "海水系统说明书"),
        ("温度调节阀", "D16", 2015, None, "水温波动大", "COOL-TCV-HUNT", "minor",
         "感温包失效", "更换感温包、复校", "感温包", 3000, 2, "D16 维护保养手册"),
        ("海底门滤器", "通用", 2010, None, "吸入真空大、泵汽蚀", "COOL-SEA-CHEST", "warning",
         "海生物堵塞", "清洗滤网、做防污处理", "滤网", 1000, 7, "海水系统说明书"),
    ],
    "sys_fuel": [
        ("燃油滤器", "D8", None, None, "进出口压差大、供油中断", "FUEL-FILTER-DP", "warning",
         "滤芯堵塞、燃油含蜡", "更换滤芯、燃油加温", "滤芯", 500, 12, "D8 维护保养手册"),
        ("燃油滤器", "D16", None, None, "启动困难、功率不足", "FUEL-FILTER-D16", "warning",
         "滤芯堵塞、油路进气", "更换滤芯、排空气", "滤芯", 500, 8, "D16 维护保养手册"),
        ("燃油输送泵", "通用", 2011, None, "供油压力不足", "FUEL-PUMP-PRESS", "major",
         "齿轮磨损、安全阀内泄", "更换齿轮组、检修安全阀", "齿轮组", 4000, 2, "燃油系统说明书"),
        ("沉淀柜", "通用", 2005, None, "底部积水、油泥沉积", "FUEL-SETTLE", "minor",
         "分水效果不良", "定期放残、清洗柜底", "无", 2000, 6, "燃油系统说明书"),
        ("燃油加热器", "通用", 2014, None, "油温不足、黏度偏高", "FUEL-HEATER", "major",
         "加热管结焦、蒸汽阀故障", "清焦、检修蒸汽阀", "加热管", 4000, 2, "燃油系统说明书"),
    ],
    "sys_monitor": [
        ("报警显示单元", "GCJB-24", 2012, None, "面板报警不显示、指示灯全灭", "MON-PANEL-GCJB", "major",
         "电源模块故障、排线松动", "查电源、紧固排线、更换显示单元", "显示单元", 8000, 3, "机舱总线制监测报警使用说明书"),
        ("报警数据采集模块", "GCJB-24", 2012, None, "32 路通道部分丢失、误报警", "MON-IO-GCJB", "critical",
         "模块供电波动、地址冲突", "核对地址、更换采集模块", "采集模块", 8000, 2, "机舱总线制监测报警使用说明书"),
        ("数据总线", "GCJB-24", 2012, None, "节点掉线、频繁误报警", "MON-BUS-GCJB", "critical",
         "终端电阻缺失、屏蔽接地不良", "补装终端电阻、整改接地", "终端电阻", None, 3, "机舱总线制监测报警使用说明书"),
        ("工控主机", "GCWJ-01", 2010, None, "画面卡死、参数不刷新", "MON-PC-GCWJ", "major",
         "主机散热不良、硬盘老化", "清灰、更换硬盘或整机", "工控机", 12000, 2, "机舱微机监测报警系统说明书"),
        ("压力传感器", "GCWJ-01", 2012, None, "显示值跳变或恒定不变", "MON-PRESS-SENSOR", "major",
         "膜片疲劳、接线氧化", "更换传感器、紧固接线", "压力传感器", 6000, 5, "机舱微机监测报警系统说明书"),
        ("温度传感器", "GCWJ-01", 2010, None, "测温偏差大", "MON-TEMP-SENSOR", "minor",
         "热电阻老化", "更换 Pt100 并复校", "Pt100", 6000, 4, "机舱微机监测报警系统说明书"),
        ("值班报警主机", "WAS-01", 2011, None, "定时器不启动、复位键无响应", "MON-BNWAS-UNIT", "critical",
         "主机程序死机、按键老化", "重启主机、更换按键面板", "按键面板", 6000, 1, "GC WAS-01 驾驶室船舶值班报警系统说明书"),
        ("值班报警复位按钮", "WAS-01", 2011, None, "按下不复位、报警持续鸣响", "MON-BNWAS-BUTTON", "major",
         "按钮接触不良、线路断线", "更换按钮、查线", "复位按钮", 4000, 2, "GC WAS-01 驾驶室船舶值班报警系统说明书"),
        ("延伸检测单元", "JCU-01", 2016, None, "主机转速/滑油压力采集异常", "MON-JCU-SIGNAL", "major",
         "信号线受干扰、采集板故障", "检查屏蔽接地、更换采集板", "采集板", 8000, 1, "柴油机智能延伸检测单元说明书"),
    ],
}


def build_demo_records(now: datetime) -> dict[str, list[dict]]:
    profiles = [
        ("DEMO-ME01", "演示主柴油机", "发动机", "D16", "主机舱", 18, 2, "host",
         [("额定功率", "500", "kW"), ("额定转速", "1800", "rpm"), ("气缸数量", "6", "缸"), ("润滑油容量", "48", "L")], "LOW-OIL-PRESSURE", "滑油压力低"),
        ("DEMO-ME02", "演示辅柴油机", "发动机", "D8", "辅机舱", 8, 3, "host",
         [("额定功率", "250", "kW"), ("额定转速", "1500", "rpm"), ("气缸数量", "6", "缸"), ("冷却液容量", "32", "L")], "HIGH-COOLANT-TEMP", "冷却水温度高"),
        ("DEMO-P01", "演示海水泵", "泵", "SW-100", "泵舱", 12, 1, "cooling",
         [("额定流量", "100", "m³/h"), ("额定压力", "0.6", "MPa"), ("额定功率", "15", "kW"), ("额定转速", "2900", "rpm")], "LOW-OUTLET-PRESSURE", "出口压力低"),
        ("DEMO-HP01", "演示液压泵", "液压", "HP-63", "舵机舱", 6, 4, "hydraulic",
         [("额定流量", "63", "L/min"), ("额定压力", "16", "MPa"), ("额定功率", "22", "kW"), ("油箱容量", "200", "L")], "HIGH-OIL-TEMP", "液压油温度高"),
        ("DEMO-G01", "演示发电机", "电气", "DG-500", "发电机舱", 4, 1, "electric",
         [("额定功率", "500", "kW"), ("额定电压", "400", "V"), ("额定频率", "50", "Hz"), ("额定转速", "1500", "rpm")], "VOLTAGE-DEVIATION", "输出电压偏差"),
        ("DEMO-AC01", "演示空压机", "气动", "AC-30", "空压机间", 0, 0, "pneumatic",
         [("额定压力", "3", "MPa"), ("额定功率", "18.5", "kW"), ("排气量", "30", "m³/h"), ("储气罐容量", "500", "L")], "HIGH-DISCHARGE-TEMP", "排气温度高"),
    ]
    from equipment_store import SYSTEM_TABLES

    records = {name: [] for name in ("equipment", "equipment_parameters", "alarm_events", "fault_events", "maintenance_records", *SYSTEM_TABLES)}
    stamp = lambda value: value.isoformat(sep=" ", timespec="seconds")
    system_labels = {
        "host": "主机系统", "electric": "电气系统", "hydraulic": "液压系统", "steering": "操舵系统",
        "pneumatic": "气动系统", "cooling": "冷却与泵组", "fuel": "燃油系统", "monitor": "监测报警系统",
    }
    for index, (code, name, category, model, location, alarms, faults, system_code, parameters, alarm_code, symptom) in enumerate(profiles):
        records["equipment"].append({"code": code, "name": name, "category": category, "model": model,
            "manufacturer": "演示设备厂（虚构）", "location": location,
            "commissioned_on": (now - timedelta(days=400 + index * 30)).date().isoformat(),
            "system_code": system_code, "system_label": system_labels.get(system_code, ""),
            "notes": "仅供系统演示，参数、事件和检修内容均为模拟记录，不可用于实际维修。"})
        records["equipment_parameters"].extend({"equipment_code": code, "name": parameter, "value": value, "unit": unit, "updated_at": stamp(now - timedelta(days=1))} for parameter, value, unit in parameters)
        for dataset, recent_count, older_count in (
            ("alarm_events", alarms, (7, 4, 5, 8, 3, 2)[index]),
            ("fault_events", faults, (1, 2, 2, 1, 1, 1)[index]),
        ):
            for period, count in (("recent", recent_count), ("older", older_count)):
                for number in range(count):
                    days = 1 + number * 28 / max(count - 1, 1) if period == "recent" else 40 + number * 5
                    happened = now - timedelta(days=days, hours=number % 6)
                    row = {"record_id": f"DEMO-{dataset}-{code}-{period}-{number + 1:03d}", "equipment_code": code,
                        "occurred_at": stamp(happened), "description": f"模拟{'报警' if dataset == 'alarm_events' else '故障'}：{symptom}，用于统计演示。",
                        "resolved_at": stamp(happened + timedelta(hours=2)) if number % 4 else ""}
                    if dataset == "alarm_events":
                        row.update(alarm_code=alarm_code, severity="critical" if number % 5 == 0 else "warning")
                    else:
                        row["fault_code"] = f"FAULT-{model}-{number + 1:02d}"
                    records[dataset].append(row)
        for visit, days_ago in enumerate((90 + index, 45 + index, 5 + index)):
            performed = now - timedelta(days=days_ago)
            records["maintenance_records"].append({"record_id": f"DEMO-MAINT-{code}-{visit + 1}", "equipment_code": code,
                "performed_at": stamp(performed), "maintenance_type": ("季度保养", "例行检修", "状态检查")[visit],
                "description": f"模拟检修：检查{name}外观、连接和运行参数，记录检查结果。",
                "technician": "演示轮机员", "next_due_at": stamp(performed + timedelta(days=30))})

    # 分系统型号知识库：不绑定任何一条船，只按"型号 -> 典型问题"组织。
    for system, rows in SYSTEM_KNOWLEDGE.items():
        for component, model, year_from, year_to, symptom, fault_code, severity, cause, action, spare, interval, occurrences, source in rows:
            records[system].append({
                "component": component, "model": model,
                "model_aliases": "、".join(MODEL_ALIASES.get(model, [model])),
                "year_from": year_from, "year_to": year_to, "symptom": symptom, "fault_code": fault_code,
                "severity": severity, "cause": cause, "action": action, "spare_part": spare,
                "interval_hours": interval,
                "source": source, "notes": f"型号知识条目，按手册与公开资料整理，参考案例 {occurrences} 例，仅供检索参考。",
                "updated_at": stamp(now - timedelta(days=1)),
            })
    return records


SYSTEM_LABELS = {
    "host": "主机系统",
    "electric": "电气系统",
    "hydraulic": "液压系统",
    "steering": "操舵系统",
    "pneumatic": "气动系统",
    "cooling": "冷却与泵组",
    "fuel": "燃油系统",
    "monitor": "监测报警系统",
}
