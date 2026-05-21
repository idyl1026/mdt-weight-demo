import csv
import json
import os
import tkinter as tk
from copy import deepcopy
from tkinter import filedialog, messagebox, ttk

try:
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

    HAS_MATPLOTLIB = True
except ModuleNotFoundError:
    plt = None
    FigureCanvasTkAgg = None
    HAS_MATPLOTLIB = False


APP_TITLE = "超级肥胖患者 MDT 闭环管理演示"
DATA_FILE = "mdt_patients.json"


DEFAULT_PLATFORM_DATA = [
    {"time": "入院", "weight": 148.0, "bmi": 57.8, "steps": 1500},
    {"time": "术前", "weight": 136.0, "bmi": 53.1, "steps": 4000},
    {"time": "术后1月", "weight": 126.0, "bmi": 49.2, "steps": 5600},
    {"time": "术后6月", "weight": 118.0, "bmi": 46.1, "steps": 7000},
    {"time": "术后12月", "weight": 100.0, "bmi": 39.1, "steps": 8500},
]


REHAB_TASK_TEMPLATE = {
    "0-24h": [
        "生命体征监测，确认 SpO2、心率和疼痛评分稳定",
        "踝泵、床上翻身、床旁坐起",
        "腹式呼吸、缩唇呼吸，每次 5-10 分钟",
        "咳嗽排痰训练，必要时结合雾化和拍背",
    ],
    "1-3天": [
        "床旁站立和短距离步行，分次完成",
        "低强度步行训练，RPE 9-11",
        "继续腹式呼吸、缩唇呼吸和吸气肌训练",
        "复核切口、血压、心率和低氧风险",
    ],
    "1-4周": [
        "逐步增加日均步数，避免长时间卧床",
        "弹力带或自重抗阻训练，避开明显疼痛关节",
        "呼吸肌训练维持每日 1-2 次",
        "营养、心理、睡眠、运动联合随访",
    ],
}


class Patient:
    def __init__(self, data):
        self.data = deepcopy(data)
        self.data.setdefault("risk_level", "")
        self.data.setdefault("risk_notes", [])
        self.data.setdefault("exercise_plan", [])
        self.data.setdefault("rehab_tasks", deepcopy(REHAB_TASK_TEMPLATE))
        self.data.setdefault("completed_tasks", {})
        self.data.setdefault("platform_data", deepcopy(DEFAULT_PLATFORM_DATA))
        self.update_bmi()

    @property
    def name(self):
        return self.data.get("name", "未命名")

    def update_bmi(self):
        height = float(self.data.get("height", 0) or 0)
        weight = float(self.data.get("weight", 0) or 0)
        if height > 0 and weight > 0:
            h_m = height / 100
            self.data["bmi"] = round(weight / (h_m * h_m), 1)
        else:
            self.data["bmi"] = 0

    def assess_risk(self):
        bmi = float(self.data.get("bmi", 0) or 0)
        heart_rate = float(self.data.get("heart_rate", 0) or 0)
        spo2 = float(self.data.get("spo2", 0) or 0)
        ahi = float(self.data.get("ahi", 0) or 0)
        sbp = float(self.data.get("sbp", 0) or 0)
        dbp = float(self.data.get("dbp", 0) or 0)
        mobility = self.data.get("mobility", "")
        joint = self.data.get("joint_status", "")

        score = 0
        notes = []

        if bmi >= 50:
            score += 3
            notes.append("BMI >= 50，属于超级肥胖高风险范围")
        elif bmi >= 40:
            score += 2
            notes.append("BMI >= 40，需强化围术期风险管理")
        elif bmi >= 30:
            score += 1
            notes.append("BMI >= 30，存在肥胖相关基础风险")

        if spo2 and spo2 < 92:
            score += 3
            notes.append("SpO2 < 92%，暂缓高强度训练并优先呼吸评估")
        elif spo2 and spo2 < 95:
            score += 1
            notes.append("SpO2 低于 95%，训练中需监测血氧")

        if ahi >= 30:
            score += 2
            notes.append("AHI >= 30，重度睡眠呼吸暂停风险")
        elif ahi >= 15:
            score += 1
            notes.append("AHI >= 15，中度睡眠呼吸暂停风险")

        if heart_rate > 110:
            score += 2
            notes.append("静息心率 > 110 次/分，运动前需复核心肺状态")
        elif heart_rate > 100:
            score += 1
            notes.append("静息心率偏快，建议低强度起步")

        if sbp >= 180 or dbp >= 110:
            score += 3
            notes.append("血压达到运动禁忌阈值，需先进行医学处理")
        elif sbp >= 160 or dbp >= 100:
            score += 1
            notes.append("血压偏高，运动中需严密监测")

        if "差" in mobility or "不能" in mobility:
            score += 2
            notes.append("运动能力差，优先床旁和低负荷训练")
        elif "一般" in mobility:
            score += 1
            notes.append("运动能力一般，需要循序渐进")

        if any(word in joint for word in ["疼", "痛", "膝", "髋", "腰"]):
            score += 1
            notes.append("存在骨关节问题，减少冲击性运动")

        if score >= 7:
            level = "高"
        elif score >= 3:
            level = "中"
        else:
            level = "低"

        contraindications = self.exercise_contraindications()
        self.data["risk_level"] = level
        self.data["risk_notes"] = notes
        self.data["contraindications"] = contraindications
        return level, notes, contraindications

    def exercise_contraindications(self):
        contraindications = []
        spo2 = float(self.data.get("spo2", 0) or 0)
        heart_rate = float(self.data.get("heart_rate", 0) or 0)
        sbp = float(self.data.get("sbp", 0) or 0)
        dbp = float(self.data.get("dbp", 0) or 0)
        glucose = float(self.data.get("glucose", 0) or 0)

        if spo2 and spo2 < 90:
            contraindications.append("SpO2 < 90%：暂停主动运动，先行氧疗/呼吸评估")
        if heart_rate > 120:
            contraindications.append("静息心率 > 120 次/分：暂停训练并复核心电/心肺风险")
        if sbp >= 180 or dbp >= 110:
            contraindications.append("血压 >= 180/110 mmHg：暂停运动并处理血压")
        if glucose and (glucose < 3.9 or glucose > 16.7):
            contraindications.append("血糖异常：需先纠正低血糖或明显高血糖")
        if not contraindications:
            contraindications.append("未触发绝对禁忌；按风险等级控制强度并监测症状")
        return contraindications

    def generate_exercise_plan(self):
        level, _, _ = self.assess_risk()
        mobility = self.data.get("mobility", "")
        joint = self.data.get("joint_status", "")
        ahi = float(self.data.get("ahi", 0) or 0)
        joint_limited = any(word in joint for word in ["疼", "痛", "膝", "髋", "腰"])
        poor_mobility = "差" in mobility or "不能" in mobility

        if level == "高":
            aerobic = ("床旁步行/功率车/水中运动优先", "10-20 分钟，可分段", "每周 4-6 次", "RPE 9-11")
            resistance = ("坐姿弹力带/自重", "8-10 次", "1-2 组", "低强度，避免屏气")
        elif level == "中":
            aerobic = ("步行、椭圆机或功率车", "20-30 分钟", "每周 5 次", "RPE 11-13")
            resistance = ("弹力带、器械小重量", "10-12 次", "2 组", "低-中强度")
        else:
            aerobic = ("快走、功率车、游泳", "30-45 分钟", "每周 5-6 次", "RPE 12-14")
            resistance = ("大肌群抗阻训练", "10-15 次", "2-3 组", "中等强度")

        if joint_limited:
            aerobic = ("功率车、水中运动、坐姿训练", aerobic[1], aerobic[2], aerobic[3])
        if poor_mobility:
            aerobic = ("床旁活动、坐站训练、短距离步行", "5-10 分钟起步，分次累积", "每日", "RPE 9-10")

        breathing_note = "腹式呼吸、缩唇呼吸每日 2-3 次；"
        if ahi >= 15:
            breathing_note += "合并 OSA 风险，重点加入吸气肌训练并配合睡眠呼吸管理"
        else:
            breathing_note += "吸气肌训练从低阻力开始，逐周递增"

        plan = [
            {
                "stage": "术前",
                "type": "有氧训练",
                "method": aerobic[0],
                "time": aerobic[1],
                "frequency": aerobic[2],
                "intensity": aerobic[3],
                "notes": "目标为降低围术期心肺风险，训练中监测心率、血压、SpO2",
            },
            {
                "stage": "术前",
                "type": "抗阻训练",
                "method": resistance[0],
                "time": f"{resistance[1]} x {resistance[2]}",
                "frequency": "每周 2-3 次",
                "intensity": resistance[3],
                "notes": "避免憋气和高冲击动作，骨关节疼痛时调整动作",
            },
            {
                "stage": "术前",
                "type": "呼吸训练",
                "method": "腹式呼吸、缩唇呼吸、吸气肌训练",
                "time": "每次 5-15 分钟",
                "frequency": "每日 2-3 次",
                "intensity": "低-中强度",
                "notes": breathing_note,
            },
            {
                "stage": "术后",
                "type": "有氧训练",
                "method": "床旁活动、走廊步行、功率车低负荷",
                "time": "5-20 分钟，分次累积",
                "frequency": "每日",
                "intensity": "RPE 9-11",
                "notes": "以早期下床、防血栓、改善肺通气为目标",
            },
            {
                "stage": "术后",
                "type": "抗阻训练",
                "method": "踝泵、坐站、弹力带轻阻力",
                "time": "8-10 次 x 1-2 组",
                "frequency": "每周 2-3 次",
                "intensity": "低强度",
                "notes": "避开切口牵拉和明显疼痛动作",
            },
            {
                "stage": "术后",
                "type": "呼吸训练",
                "method": "腹式呼吸、缩唇呼吸、咳嗽排痰、吸气肌训练",
                "time": "每次 5-10 分钟",
                "frequency": "每日 3 次",
                "intensity": "低强度",
                "notes": "呼吸康复贯穿术后早期，预防肺不张和低氧",
            },
            {
                "stage": "平台期",
                "type": "有氧训练",
                "method": "快走、功率车、水中运动或间歇训练",
                "time": "30-60 分钟",
                "frequency": "每周 5-6 次",
                "intensity": "RPE 12-14",
                "notes": "根据体重下降速度、步数和疲劳感动态调整",
            },
            {
                "stage": "平台期",
                "type": "抗阻训练",
                "method": "全身大肌群抗阻，重点保护膝髋腰",
                "time": "10-15 次 x 2-3 组",
                "frequency": "每周 2-3 次",
                "intensity": "中等强度",
                "notes": "维持肌肉量，提高基础代谢，避免只做有氧",
            },
            {
                "stage": "平台期",
                "type": "呼吸训练",
                "method": "缩唇呼吸、腹式呼吸、吸气肌训练维持",
                "time": "每次 10-15 分钟",
                "frequency": "每日 1-2 次",
                "intensity": "低-中强度",
                "notes": "睡眠呼吸暂停或活动后气促者继续强化",
            },
        ]
        self.data["exercise_plan"] = plan
        return plan

    def trend_advice(self):
        points = self.data.get("platform_data", [])
        if len(points) < 2:
            return "随访点不足，建议补录体重、BMI 和日均步数。"
        last = points[-1]
        prev = points[-2]
        weight_delta = float(last["weight"]) - float(prev["weight"])
        steps_delta = float(last["steps"]) - float(prev["steps"])
        if weight_delta >= -1 and steps_delta <= 500:
            return "体重下降趋缓且步数增长不足：建议启动平台期再干预，复核饮食、抗阻训练和睡眠呼吸管理。"
        if weight_delta > 0:
            return "体重反弹：建议 MDT 复盘能量摄入、药物/手术随访、心理睡眠和运动依从性。"
        return "趋势良好：继续当前处方，并逐步提高抗阻训练质量和日均活动量。"

    def to_json(self):
        return deepcopy(self.data)


class ScrollFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")


class TkLineChart(ttk.Frame):
    def __init__(self, parent, width=460, height=360):
        super().__init__(parent)
        self.width = width
        self.height = height
        self.canvas = tk.Canvas(self, width=width, height=height, bg="white", highlightthickness=1, highlightbackground="#c9c9c9")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.draw(getattr(self, "last_title", ""), getattr(self, "last_points", [])))
        self.last_title = ""
        self.last_points = []

    def draw(self, title, points):
        self.last_title = title
        self.last_points = deepcopy(points)
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), self.width)
        height = max(self.canvas.winfo_height(), self.height)
        pad_l, pad_r, pad_t, pad_b = 54, 18, 44, 58
        plot_w = width - pad_l - pad_r
        plot_h = height - pad_t - pad_b
        if not points:
            self.canvas.create_text(width / 2, height / 2, text="请选择患者", fill="#555")
            return

        self.canvas.create_text(width / 2, 18, text=title, font=("Microsoft YaHei", 11, "bold"), fill="#222")
        self.canvas.create_line(pad_l, pad_t, pad_l, pad_t + plot_h, fill="#555")
        self.canvas.create_line(pad_l, pad_t + plot_h, pad_l + plot_w, pad_t + plot_h, fill="#555")

        labels = [str(p["time"]) for p in points]
        series = [
            ("体重", [float(p["weight"]) for p in points], "#1f77b4"),
            ("BMI", [float(p["bmi"]) for p in points], "#d62728"),
            ("步数", [float(p["steps"]) for p in points], "#2ca02c"),
        ]

        for i in range(5):
            y = pad_t + plot_h - i * plot_h / 4
            self.canvas.create_line(pad_l, y, pad_l + plot_w, y, fill="#e8e8e8")

        x_positions = []
        count = max(len(points) - 1, 1)
        for idx, label in enumerate(labels):
            x = pad_l + idx * plot_w / count
            x_positions.append(x)
            self.canvas.create_line(x, pad_t + plot_h, x, pad_t + plot_h + 4, fill="#555")
            self.canvas.create_text(x, pad_t + plot_h + 24, text=label, angle=25, fill="#333", font=("Microsoft YaHei", 8))

        legend_x = pad_l
        for name, values, color in series:
            min_v, max_v = min(values), max(values)
            span = max(max_v - min_v, 1)
            coords = []
            for idx, value in enumerate(values):
                x = x_positions[idx]
                y = pad_t + plot_h - ((value - min_v) / span) * plot_h
                coords.extend([x, y])
                self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=color, outline=color)
            if len(coords) >= 4:
                self.canvas.create_line(*coords, fill=color, width=2, smooth=True)
            self.canvas.create_rectangle(legend_x, height - 22, legend_x + 12, height - 10, fill=color, outline=color)
            self.canvas.create_text(legend_x + 18, height - 16, text=name, anchor="w", fill="#333", font=("Microsoft YaHei", 9))
            legend_x += 74

        self.canvas.create_text(
            pad_l,
            pad_t - 12,
            text="各指标按自身范围归一化显示",
            anchor="w",
            fill="#666",
            font=("Microsoft YaHei", 8),
        )


class MDTApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1380x820")
        self.root.minsize(1180, 720)

        if HAS_MATPLOTLIB:
            plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False

        self.data_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DATA_FILE)
        self.patients = []
        self.current_index = None
        self.form_vars = {}
        self.task_vars = {}

        self.build_layout()
        self.seed_demo_data()
        self.load_data(silent=True)
        self.refresh_patient_list()
        if self.patients:
            self.select_patient_by_index(0)

    def build_layout(self):
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(1, weight=1)

        header = ttk.Frame(self.root, padding=(10, 8))
        header.grid(row=0, column=0, columnspan=3, sticky="ew")
        ttk.Label(header, text=APP_TITLE, font=("Microsoft YaHei", 16, "bold")).pack(side="left")

        self.sidebar = ttk.Frame(self.root, padding=8)
        self.sidebar.grid(row=1, column=0, sticky="nsw")
        self.sidebar.rowconfigure(1, weight=1)

        ttk.Label(self.sidebar, text="患者列表", font=("Microsoft YaHei", 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        self.patient_list = tk.Listbox(self.sidebar, width=24, height=26, exportselection=False)
        self.patient_list.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=6)
        self.patient_list.bind("<<ListboxSelect>>", self.on_patient_select)

        ttk.Button(self.sidebar, text="新建", command=self.new_patient).grid(row=2, column=0, sticky="ew", padx=1)
        ttk.Button(self.sidebar, text="保存", command=self.save_current_patient).grid(row=2, column=1, sticky="ew", padx=1)
        ttk.Button(self.sidebar, text="删除", command=self.delete_patient).grid(row=2, column=2, sticky="ew", padx=1)

        self.center = ttk.Frame(self.root, padding=(4, 0))
        self.center.grid(row=1, column=1, sticky="nsew")
        self.center.rowconfigure(0, weight=1)
        self.center.columnconfigure(0, weight=1)

        self.notebook = ttk.Notebook(self.center)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)

        self.patient_tab = ScrollFrame(self.notebook)
        self.risk_tab = ttk.Frame(self.notebook, padding=10)
        self.exercise_tab = ttk.Frame(self.notebook, padding=10)
        self.rehab_tab = ScrollFrame(self.notebook)
        self.platform_tab = ttk.Frame(self.notebook, padding=10)
        self.data_tab = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.patient_tab, text="患者信息")
        self.notebook.add(self.risk_tab, text="术前评估")
        self.notebook.add(self.exercise_tab, text="运动处方")
        self.notebook.add(self.rehab_tab, text="康复路径")
        self.notebook.add(self.platform_tab, text="平台期随访")
        self.notebook.add(self.data_tab, text="数据管理")

        self.right = ttk.Frame(self.root, padding=8)
        self.right.grid(row=1, column=2, sticky="nse")
        ttk.Label(self.right, text="指标趋势", font=("Microsoft YaHei", 11, "bold")).pack(anchor="w")
        if HAS_MATPLOTLIB:
            self.fig, self.ax_weight = plt.subplots(figsize=(4.8, 4.0), dpi=100)
            self.canvas = FigureCanvasTkAgg(self.fig, master=self.right)
            self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=6)
            self.tk_chart = None
        else:
            self.fig = None
            self.ax_weight = None
            self.canvas = None
            self.tk_chart = TkLineChart(self.right, width=460, height=360)
            self.tk_chart.pack(fill="both", expand=True, pady=6)
        self.trend_label = ttk.Label(self.right, text="请选择患者查看趋势", wraplength=390, justify="left")
        self.trend_label.pack(fill="x", pady=(2, 8))

        self.status_var = tk.StringVar(value="就绪")
        status = ttk.Label(self.root, textvariable=self.status_var, anchor="w", padding=(10, 4), relief="sunken")
        status.grid(row=2, column=0, columnspan=3, sticky="ew")

        self.build_patient_tab()
        self.build_risk_tab()
        self.build_exercise_tab()
        self.build_rehab_tab()
        self.build_platform_tab()
        self.build_data_tab()

    def build_patient_tab(self):
        fields = [
            ("name", "姓名", "entry"),
            ("sex", "性别", "combo:男,女"),
            ("age", "年龄", "entry"),
            ("height", "身高(cm)", "entry"),
            ("weight", "体重(kg)", "entry"),
            ("bmi", "BMI(自动)", "readonly"),
            ("heart_rate", "心率(次/分)", "entry"),
            ("sbp", "收缩压(mmHg)", "entry"),
            ("dbp", "舒张压(mmHg)", "entry"),
            ("spo2", "SpO2(%)", "entry"),
            ("ahi", "AHI(次/小时)", "entry"),
            ("glucose", "血糖(mmol/L)", "entry"),
            ("lipids", "血脂", "entry"),
            ("hba1c", "HbA1c(%)", "entry"),
            ("joint_status", "骨关节情况", "text"),
            ("mobility", "运动能力", "combo:良好,一般,差/需辅助,不能独立步行"),
        ]

        form = ttk.Frame(self.patient_tab.inner, padding=12)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        for idx, (key, label, kind) in enumerate(fields):
            row = idx // 2
            col = (idx % 2) * 2
            ttk.Label(form, text=label).grid(row=row, column=col, sticky="w", padx=6, pady=5)
            if kind.startswith("combo:"):
                var = tk.StringVar()
                values = kind.split(":", 1)[1].split(",")
                widget = ttk.Combobox(form, textvariable=var, values=values, state="readonly")
                widget.grid(row=row, column=col + 1, sticky="ew", padx=6, pady=5)
                self.form_vars[key] = var
            elif kind == "text":
                widget = tk.Text(form, height=3, width=30, wrap="word")
                widget.grid(row=row, column=col + 1, sticky="ew", padx=6, pady=5)
                self.form_vars[key] = widget
            else:
                var = tk.StringVar()
                state = "readonly" if kind == "readonly" else "normal"
                widget = ttk.Entry(form, textvariable=var, state=state)
                widget.grid(row=row, column=col + 1, sticky="ew", padx=6, pady=5)
                self.form_vars[key] = var

        actions = ttk.Frame(form)
        actions.grid(row=9, column=0, columnspan=4, sticky="ew", pady=12)
        ttk.Button(actions, text="保存患者档案", command=self.save_current_patient).pack(side="left", padx=4)
        ttk.Button(actions, text="重新计算 BMI", command=self.update_bmi_from_form).pack(side="left", padx=4)
        ttk.Button(actions, text="生成术前风险评估", command=self.assess_current_patient).pack(side="left", padx=4)

        self.profile_output = tk.Text(form, height=10, wrap="word")
        self.profile_output.grid(row=10, column=0, columnspan=4, sticky="nsew", padx=6, pady=6)
        form.rowconfigure(10, weight=1)

    def build_risk_tab(self):
        self.risk_tab.columnconfigure(0, weight=1)
        ttk.Button(self.risk_tab, text="执行术前风险评估", command=self.assess_current_patient).grid(row=0, column=0, sticky="w")
        self.risk_summary = tk.Text(self.risk_tab, height=22, wrap="word")
        self.risk_summary.grid(row=1, column=0, sticky="nsew", pady=8)
        self.risk_tab.rowconfigure(1, weight=1)

    def build_exercise_tab(self):
        self.exercise_tab.rowconfigure(1, weight=1)
        self.exercise_tab.columnconfigure(0, weight=1)
        ttk.Button(self.exercise_tab, text="生成个体化运动处方", command=self.generate_exercise_plan).grid(row=0, column=0, sticky="w")
        cols = ("stage", "type", "method", "time", "frequency", "intensity", "notes")
        self.exercise_tree = ttk.Treeview(self.exercise_tab, columns=cols, show="headings", height=16)
        headings = {
            "stage": "阶段",
            "type": "训练类型",
            "method": "方式",
            "time": "时间/次数",
            "frequency": "频率",
            "intensity": "强度",
            "notes": "注意事项",
        }
        widths = {"stage": 70, "type": 90, "method": 170, "time": 140, "frequency": 110, "intensity": 100, "notes": 280}
        for col in cols:
            self.exercise_tree.heading(col, text=headings[col])
            self.exercise_tree.column(col, width=widths[col], anchor="w")
        self.exercise_tree.grid(row=1, column=0, sticky="nsew", pady=8)

    def build_rehab_tab(self):
        container = ttk.Frame(self.rehab_tab.inner, padding=12)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="术后康复路径任务", font=("Microsoft YaHei", 12, "bold")).pack(anchor="w")
        self.rehab_container = ttk.Frame(container)
        self.rehab_container.pack(fill="both", expand=True, pady=8)
        ttk.Button(container, text="保存完成状态", command=self.save_rehab_status).pack(anchor="w")

    def build_platform_tab(self):
        self.platform_tab.rowconfigure(1, weight=1)
        self.platform_tab.columnconfigure(0, weight=1)
        actions = ttk.Frame(self.platform_tab)
        actions.grid(row=0, column=0, sticky="ew")
        ttk.Button(actions, text="刷新趋势图", command=self.plot_platform).pack(side="left", padx=4)
        ttk.Button(actions, text="添加模拟随访点", command=self.add_followup_point).pack(side="left", padx=4)

        cols = ("time", "weight", "bmi", "steps")
        self.platform_tree = ttk.Treeview(self.platform_tab, columns=cols, show="headings", height=12)
        for col, heading in zip(cols, ("时间点", "体重(kg)", "BMI", "日均步数")):
            self.platform_tree.heading(col, text=heading)
            self.platform_tree.column(col, width=120, anchor="center")
        self.platform_tree.grid(row=1, column=0, sticky="nsew", pady=8)
        self.platform_advice = ttk.Label(self.platform_tab, text="", wraplength=760, justify="left")
        self.platform_advice.grid(row=2, column=0, sticky="ew")

    def build_data_tab(self):
        self.data_tab.columnconfigure(0, weight=1)
        ttk.Label(self.data_tab, text="本地数据保存与导出", font=("Microsoft YaHei", 12, "bold")).grid(row=0, column=0, sticky="w")
        buttons = ttk.Frame(self.data_tab)
        buttons.grid(row=1, column=0, sticky="w", pady=10)
        ttk.Button(buttons, text="保存到 JSON", command=self.save_data).pack(side="left", padx=4)
        ttk.Button(buttons, text="从 JSON 载入", command=lambda: self.load_data(silent=False)).pack(side="left", padx=4)
        ttk.Button(buttons, text="导出 JSON", command=self.export_json).pack(side="left", padx=4)
        ttk.Button(buttons, text="导出 CSV", command=self.export_csv).pack(side="left", padx=4)
        self.data_info = tk.Text(self.data_tab, height=20, wrap="word")
        self.data_info.grid(row=2, column=0, sticky="nsew", pady=8)
        self.data_tab.rowconfigure(2, weight=1)

    def seed_demo_data(self):
        demo = Patient(
            {
                "name": "演示患者A",
                "sex": "男",
                "age": 36,
                "height": 160,
                "weight": 148,
                "heart_rate": 96,
                "sbp": 152,
                "dbp": 96,
                "spo2": 93,
                "ahi": 42,
                "glucose": 8.6,
                "lipids": "TG 2.8 mmol/L，LDL-C 3.4 mmol/L",
                "hba1c": 7.2,
                "joint_status": "双膝疼痛，长距离步行后加重",
                "mobility": "一般",
                "platform_data": deepcopy(DEFAULT_PLATFORM_DATA),
            }
        )
        demo.assess_risk()
        demo.generate_exercise_plan()
        self.patients = [demo]

    def current_patient(self):
        if self.current_index is None or self.current_index >= len(self.patients):
            return None
        return self.patients[self.current_index]

    def refresh_patient_list(self):
        self.patient_list.delete(0, tk.END)
        for patient in self.patients:
            bmi = patient.data.get("bmi", 0)
            risk = patient.data.get("risk_level", "未评估") or "未评估"
            self.patient_list.insert(tk.END, f"{patient.name} | BMI {bmi} | {risk}风险")

    def on_patient_select(self, _event=None):
        selection = self.patient_list.curselection()
        if selection:
            self.select_patient_by_index(selection[0])

    def select_patient_by_index(self, index):
        self.current_index = index
        self.patient_list.selection_clear(0, tk.END)
        self.patient_list.selection_set(index)
        self.patient_list.activate(index)
        self.load_patient_to_form()
        self.refresh_all_views()

    def load_patient_to_form(self):
        patient = self.current_patient()
        if not patient:
            return
        for key, widget in self.form_vars.items():
            value = patient.data.get(key, "")
            if isinstance(widget, tk.Text):
                widget.delete("1.0", tk.END)
                widget.insert("1.0", str(value))
            else:
                widget.set(str(value))
        self.update_profile_output()

    def get_form_data(self):
        data = {}
        for key, widget in self.form_vars.items():
            if isinstance(widget, tk.Text):
                data[key] = widget.get("1.0", tk.END).strip()
            else:
                data[key] = widget.get().strip()

        numeric_fields = ["age", "height", "weight", "bmi", "heart_rate", "sbp", "dbp", "spo2", "ahi", "glucose", "hba1c"]
        for field in numeric_fields:
            if data.get(field) == "":
                data[field] = 0
            else:
                try:
                    if field == "age":
                        data[field] = int(float(data[field]))
                    else:
                        data[field] = float(data[field])
                except ValueError:
                    raise ValueError(f"{field} 需要输入数字")
        if not data.get("name"):
            raise ValueError("姓名不能为空")
        return data

    def new_patient(self):
        patient = Patient(
            {
                "name": f"新患者{len(self.patients) + 1}",
                "sex": "男",
                "age": 30,
                "height": 165,
                "weight": 120,
                "heart_rate": 88,
                "sbp": 140,
                "dbp": 90,
                "spo2": 95,
                "ahi": 20,
                "glucose": 6.8,
                "lipids": "待录入",
                "hba1c": 6.5,
                "joint_status": "待评估",
                "mobility": "一般",
                "platform_data": deepcopy(DEFAULT_PLATFORM_DATA),
            }
        )
        patient.assess_risk()
        self.patients.append(patient)
        self.refresh_patient_list()
        self.select_patient_by_index(len(self.patients) - 1)
        self.set_status("已新建患者档案")

    def delete_patient(self):
        patient = self.current_patient()
        if not patient:
            return
        if not messagebox.askyesno("确认删除", f"确定删除 {patient.name} 吗？"):
            return
        del self.patients[self.current_index]
        self.current_index = None
        self.refresh_patient_list()
        if self.patients:
            self.select_patient_by_index(0)
        else:
            self.clear_views()
        self.save_data(silent=True)
        self.set_status("已删除患者")

    def save_current_patient(self):
        try:
            form_data = self.get_form_data()
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))
            return

        if self.current_patient():
            existing = self.current_patient().to_json()
            existing.update(form_data)
            patient = Patient(existing)
            patient.assess_risk()
            self.patients[self.current_index] = patient
        else:
            patient = Patient(form_data)
            patient.assess_risk()
            self.patients.append(patient)
            self.current_index = len(self.patients) - 1

        self.refresh_patient_list()
        self.select_patient_by_index(self.current_index)
        self.save_data(silent=True)
        self.set_status("患者档案已保存")

    def update_bmi_from_form(self):
        try:
            data = self.get_form_data()
            patient = Patient(data)
            self.form_vars["bmi"].set(str(patient.data["bmi"]))
            self.set_status("BMI 已重新计算")
        except ValueError as exc:
            messagebox.showerror("输入错误", str(exc))

    def assess_current_patient(self):
        self.save_current_patient()
        patient = self.current_patient()
        if not patient:
            return
        level, notes, contraindications = patient.assess_risk()
        self.refresh_patient_list()
        self.show_risk_summary(level, notes, contraindications)
        self.set_status(f"当前患者：{patient.name} | 术前评估：{level}风险")

    def show_risk_summary(self, level, notes, contraindications):
        patient = self.current_patient()
        if not patient:
            return
        lines = [
            f"患者：{patient.name}",
            f"BMI：{patient.data.get('bmi')} | SpO2：{patient.data.get('spo2')}% | AHI：{patient.data.get('ahi')}",
            f"血压：{patient.data.get('sbp')}/{patient.data.get('dbp')} mmHg | 心率：{patient.data.get('heart_rate')} 次/分",
            "",
            f"风险等级：{level}",
            "",
            "风险依据：",
        ]
        lines.extend([f"- {note}" for note in notes] or ["- 未发现明显高危触发项"])
        lines.append("")
        lines.append("运动禁忌/限制提示：")
        lines.extend([f"- {item}" for item in contraindications])
        lines.append("")
        lines.append("MDT 建议：运动医学、营养、外科、麻醉、呼吸睡眠和心理管理协同，呼吸康复贯穿术前、术后和平台期。")
        self.risk_summary.delete("1.0", tk.END)
        self.risk_summary.insert("1.0", "\n".join(lines))

    def generate_exercise_plan(self):
        patient = self.current_patient()
        if not patient:
            messagebox.showwarning("提示", "请先选择患者")
            return
        self.save_current_patient()
        patient = self.current_patient()
        plan = patient.generate_exercise_plan()
        self.refresh_exercise_table(plan)
        self.save_data(silent=True)
        self.set_status(f"当前患者：{patient.name} | 已生成运动处方")

    def refresh_exercise_table(self, plan=None):
        patient = self.current_patient()
        self.exercise_tree.delete(*self.exercise_tree.get_children())
        if not patient:
            return
        plan = plan or patient.data.get("exercise_plan", [])
        for row in plan:
            self.exercise_tree.insert(
                "",
                tk.END,
                values=(
                    row.get("stage", ""),
                    row.get("type", ""),
                    row.get("method", ""),
                    row.get("time", ""),
                    row.get("frequency", ""),
                    row.get("intensity", ""),
                    row.get("notes", ""),
                ),
            )

    def refresh_rehab_tasks(self):
        for child in self.rehab_container.winfo_children():
            child.destroy()
        self.task_vars = {}
        patient = self.current_patient()
        if not patient:
            return
        completed = patient.data.setdefault("completed_tasks", {})
        tasks = patient.data.setdefault("rehab_tasks", deepcopy(REHAB_TASK_TEMPLATE))

        for stage, items in tasks.items():
            frame = ttk.LabelFrame(self.rehab_container, text=stage, padding=8)
            frame.pack(fill="x", expand=True, pady=6)
            for item in items:
                key = f"{stage}|{item}"
                var = tk.BooleanVar(value=bool(completed.get(key, False)))
                ttk.Checkbutton(frame, text=item, variable=var).pack(anchor="w", pady=2)
                self.task_vars[key] = var

    def save_rehab_status(self):
        patient = self.current_patient()
        if not patient:
            return
        patient.data["completed_tasks"] = {key: var.get() for key, var in self.task_vars.items()}
        self.save_data(silent=True)
        done = sum(1 for var in self.task_vars.values() if var.get())
        total = len(self.task_vars)
        self.set_status(f"当前患者：{patient.name} | 康复任务完成 {done}/{total}")

    def refresh_platform_table(self):
        patient = self.current_patient()
        self.platform_tree.delete(*self.platform_tree.get_children())
        if not patient:
            return
        for row in patient.data.get("platform_data", []):
            self.platform_tree.insert("", tk.END, values=(row["time"], row["weight"], row["bmi"], row["steps"]))
        advice = patient.trend_advice()
        self.platform_advice.config(text=f"趋势提示：{advice}")
        self.trend_label.config(text=advice)

    def add_followup_point(self):
        patient = self.current_patient()
        if not patient:
            return
        data = patient.data.setdefault("platform_data", deepcopy(DEFAULT_PLATFORM_DATA))
        last = data[-1]
        next_index = len(data) + 1
        next_weight = max(60, round(float(last["weight"]) - 1.5, 1))
        height = float(patient.data.get("height", 160) or 160) / 100
        data.append(
            {
                "time": f"随访{next_index}",
                "weight": next_weight,
                "bmi": round(next_weight / (height * height), 1),
                "steps": int(float(last["steps"]) + 400),
            }
        )
        self.refresh_platform_table()
        self.plot_platform()
        self.save_data(silent=True)
        self.set_status("已添加模拟随访点")

    def plot_platform(self):
        patient = self.current_patient()
        if not patient:
            if HAS_MATPLOTLIB:
                self.ax_weight.clear()
                self.ax_weight.set_title("请选择患者")
                self.canvas.draw()
            else:
                self.tk_chart.draw("请选择患者", [])
            return

        points = patient.data.get("platform_data", [])
        if not HAS_MATPLOTLIB:
            self.tk_chart.draw(f"{patient.name} 平台期趋势", points)
            self.refresh_platform_table()
            return

        self.ax_weight.clear()
        self.fig.clear()
        self.ax_weight = self.fig.add_subplot(111)
        x = [p["time"] for p in points]
        weight = [float(p["weight"]) for p in points]
        bmi = [float(p["bmi"]) for p in points]
        steps = [float(p["steps"]) for p in points]

        self.ax_weight.plot(x, weight, marker="o", color="#1f77b4", label="体重(kg)")
        self.ax_weight.plot(x, bmi, marker="s", color="#d62728", label="BMI")
        self.ax_weight.set_ylabel("体重 / BMI")
        self.ax_weight.tick_params(axis="x", rotation=25)
        ax_steps = self.ax_weight.twinx()
        ax_steps.plot(x, steps, marker="^", color="#2ca02c", label="日均步数")
        ax_steps.set_ylabel("日均步数")

        lines, labels = self.ax_weight.get_legend_handles_labels()
        lines2, labels2 = ax_steps.get_legend_handles_labels()
        self.ax_weight.legend(lines + lines2, labels + labels2, loc="best")
        self.ax_weight.set_title(f"{patient.name} 平台期趋势")
        self.fig.tight_layout()
        self.canvas.draw()
        self.refresh_platform_table()

    def refresh_all_views(self):
        patient = self.current_patient()
        if not patient:
            self.clear_views()
            return
        self.update_profile_output()
        level = patient.data.get("risk_level", "")
        if level:
            self.show_risk_summary(level, patient.data.get("risk_notes", []), patient.data.get("contraindications", []))
        self.refresh_exercise_table()
        self.refresh_rehab_tasks()
        self.refresh_platform_table()
        self.plot_platform()
        self.refresh_data_info()
        self.set_status(f"当前患者：{patient.name} | 模块：{self.current_tab_name()}")

    def update_profile_output(self):
        patient = self.current_patient()
        if not patient:
            return
        profile = [
            f"患者档案：{patient.name}",
            f"性别/年龄：{patient.data.get('sex')} / {patient.data.get('age')} 岁",
            f"身高/体重/BMI：{patient.data.get('height')} cm / {patient.data.get('weight')} kg / {patient.data.get('bmi')}",
            f"生命体征：心率 {patient.data.get('heart_rate')} 次/分，血压 {patient.data.get('sbp')}/{patient.data.get('dbp')} mmHg，SpO2 {patient.data.get('spo2')}%",
            f"AHI：{patient.data.get('ahi')} 次/小时",
            f"代谢指标：血糖 {patient.data.get('glucose')} mmol/L，血脂 {patient.data.get('lipids')}，HbA1c {patient.data.get('hba1c')}%",
            f"骨关节情况：{patient.data.get('joint_status')}",
            f"运动能力：{patient.data.get('mobility')}",
            f"术前风险：{patient.data.get('risk_level') or '未评估'}",
        ]
        self.profile_output.delete("1.0", tk.END)
        self.profile_output.insert("1.0", "\n".join(profile))

    def refresh_data_info(self):
        info = {
            "data_file": self.data_path,
            "patient_count": len(self.patients),
            "current_patient": self.current_patient().name if self.current_patient() else "",
            "saved_fields": [
                "患者基本信息",
                "心肺/代谢/骨关节/运动能力",
                "术前风险评估",
                "运动处方",
                "康复任务完成状态",
                "平台期趋势数据",
            ],
        }
        self.data_info.delete("1.0", tk.END)
        self.data_info.insert("1.0", json.dumps(info, ensure_ascii=False, indent=2))

    def clear_views(self):
        for widget in self.form_vars.values():
            if isinstance(widget, tk.Text):
                widget.delete("1.0", tk.END)
            else:
                widget.set("")
        self.profile_output.delete("1.0", tk.END)
        self.risk_summary.delete("1.0", tk.END)
        self.exercise_tree.delete(*self.exercise_tree.get_children())
        self.platform_tree.delete(*self.platform_tree.get_children())
        self.trend_label.config(text="请选择患者查看趋势")
        if HAS_MATPLOTLIB:
            self.ax_weight.clear()
            self.canvas.draw()
        else:
            self.tk_chart.draw("请选择患者", [])

    def current_tab_name(self):
        tab_id = self.notebook.select()
        return self.notebook.tab(tab_id, "text") if tab_id else ""

    def on_tab_changed(self, _event=None):
        patient = self.current_patient()
        patient_name = patient.name if patient else "无"
        self.set_status(f"当前患者：{patient_name} | 模块：{self.current_tab_name()}")

    def save_data(self, silent=False):
        payload = [patient.to_json() for patient in self.patients]
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        self.refresh_data_info()
        if not silent:
            messagebox.showinfo("保存成功", f"已保存到：\n{self.data_path}")
        self.set_status(f"已保存 JSON：{self.data_path}")

    def load_data(self, silent=False):
        if not os.path.exists(self.data_path):
            if not silent:
                messagebox.showwarning("未找到数据", "当前目录没有 mdt_patients.json，将使用演示数据。")
            return
        try:
            with open(self.data_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            self.patients = [Patient(item) for item in payload]
            self.refresh_patient_list()
            if self.patients:
                self.select_patient_by_index(0)
            if not silent:
                messagebox.showinfo("载入成功", f"已载入：\n{self.data_path}")
        except Exception as exc:
            messagebox.showerror("载入失败", str(exc))

    def export_json(self):
        path = filedialog.asksaveasfilename(
            title="导出 JSON",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json")],
            initialfile="mdt_patients_export.json",
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump([p.to_json() for p in self.patients], f, ensure_ascii=False, indent=2)
        self.set_status(f"已导出 JSON：{path}")

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            title="导出 CSV",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")],
            initialfile="mdt_patients_export.csv",
        )
        if not path:
            return
        fields = [
            "name",
            "sex",
            "age",
            "height",
            "weight",
            "bmi",
            "heart_rate",
            "sbp",
            "dbp",
            "spo2",
            "ahi",
            "glucose",
            "lipids",
            "hba1c",
            "joint_status",
            "mobility",
            "risk_level",
        ]
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for patient in self.patients:
                row = {field: patient.data.get(field, "") for field in fields}
                writer.writerow(row)
        self.set_status(f"已导出 CSV：{path}")

    def set_status(self, text):
        self.status_var.set(text)


def main():
    root = tk.Tk()
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    elif "clam" in style.theme_names():
        style.theme_use("clam")
    MDTApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
