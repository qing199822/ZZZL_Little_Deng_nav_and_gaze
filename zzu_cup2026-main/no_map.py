import tkinter as tk
from tkinter import messagebox, filedialog
import os
import json
import math
import pos_note  # 需要读取里面的常量

class BatchMarkApp:
    def __init__(self, root):
        self.root = root
        self.root.title("文字批量标点转换器 (No-Map 极速版)")
        self.root.geometry("450x450")
        self.root.attributes("-topmost", True)

        self.removed_cells = []
        self.origin_pos = None
        self.axis_angle = 0.0
        self.coord_map = {}

        # 1. 加载配置并构建网格映射
        self.load_config_and_build_map()
        
        # 2. 绘制极简UI
        self.setup_ui()

    def load_config_and_build_map(self):
        """静默加载 map_layout_aggressive.json 并建立逻辑行/列与实际坐标的映射"""
        config_path = os.path.join(os.path.dirname(__file__), "map_layout_aggressive.json")
        if not os.path.exists(config_path):
            messagebox.showwarning("警告", "未找到 map_layout_aggressive.json，请确保它在同级目录下！")
            return
            
        try:
            with open(config_path, 'r') as f:
                ld = json.load(f)
                
            # 获取删去的格子
            for col, row in ld.get("removed_cells", []):
                self.removed_cells.append((col, row))
                
            # 获取原点和旋转角度
            origin_data = ld.get("origin_pos")
            if origin_data:
                self.origin_pos = tuple(origin_data)
                self.axis_angle = ld.get("axis_angle", 0.0)
            else:
                messagebox.showerror("错误", "配置文件中未设置地图原点！")
                
            # 构建 coord_map (行 列 -> 实际网格 col, row 的映射，剔除被删掉的格子)
            v = [(c, r) for r in range(pos_note.ROWS) for c in range(pos_note.COLS) if (c, r) not in self.removed_cells]
            r2c = {}
            for c, r in v:
                if r not in r2c: r2c[r] = []
                r2c[r].append(c)
                
            self.coord_map.clear()
            for nr, orr in enumerate(sorted(r2c.keys())):
                for nc, oc in enumerate(sorted(r2c[orr])):
                    # 键：(逻辑行, 逻辑列)，值：(物理列, 物理行)
                    self.coord_map[(nr+1, nc+1)] = (oc, orr)
                    
        except Exception as e:
            messagebox.showerror("错误", f"解析配置文件失败: {e}")

    def setup_ui(self):
        status_text = "✅ 场地配置加载成功" if self.origin_pos else "❌ 未读取到原点，无法计算"
        color = "green" if self.origin_pos else "red"
        tk.Label(self.root, text=status_text, fg=color, font=("Arial", 10, "bold")).pack(pady=5)

        tk.Label(self.root, text="格式: [行] [列] [类型] [边] [位置] (空格隔开)", font=("Arial", 10, "bold")).pack(pady=5)
        
        instructions = (
            "📌 说明：\n"
            "类型：0=QR码，1=宝宝\n"
            "边向：1=上，2=右，3=下，4=左\n"
            "示例：2 3 0 1 3 (第2行第3列的上边，第3个步进位标QR码)"
        )
        tk.Label(self.root, text=instructions, justify=tk.LEFT, fg="#555").pack(padx=20, anchor=tk.W)

        # 文本输入区
        self.text_input = tk.Text(self.root, width=50, height=12)
        self.text_input.pack(padx=20, pady=10, fill=tk.BOTH, expand=True)

        # 底部按钮
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        
        tk.Button(btn_frame, text="🧹 清空", command=lambda: self.text_input.delete("1.0", tk.END)).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="🚀 解析并导出 JSON", bg="#90EE90", font=("Arial", 10, "bold"), command=self.parse_and_export).pack(side=tk.LEFT, padx=10)

    def parse_and_export(self):
        if not self.origin_pos:
            messagebox.showerror("错误", "缺失原点坐标，无法将相对像素转换为物理米！")
            return
            
        txt = self.text_input.get("1.0", tk.END).strip()
        if not txt:
            messagebox.showwarning("提示", "请输入坐标文本！")
            return

        result_data = {"QR": [], "Baby": []}
        parsed_points = [] # 用于防重检测 (ux, uy)
        
        success_count = 0
        error_count = 0

        # 开始逐行解析
        for line in txt.split('\n'):
            line = line.strip()
            if not line: continue
            
            parts = line.split()
            if len(parts) != 5:
                error_count += 1
                continue
                
            try:
                r, c, mt, ed, ps = map(int, parts)
                
                # 查表获取实际的物理格数
                if (r, c) not in self.coord_map:
                    error_count += 1
                    continue
                    
                oc, orr = self.coord_map[(r, c)]
                
                # 获取该格子左上角的基准像素坐标
                ux, uy = oc * pos_note.CELL_SIZE, orr * pos_note.CELL_SIZE
                step = 20.0
                
                # 根据“边”和“位置”在格子上滑动累加像素
                if ed == 1: # Top
                    ux += (ps - 1) * step
                elif ed == 2: # Right
                    ux += pos_note.CELL_SIZE
                    uy += (ps - 1) * step
                elif ed == 3: # Bottom
                    uy += pos_note.CELL_SIZE
                    ux += (ps - 1) * step
                elif ed == 4: # Left
                    uy += (ps - 1) * step

                # 去重逻辑：太近的点丢弃
                is_dup = False
                for ex_ux, ex_uy in parsed_points:
                    if math.hypot(ex_ux - ux, ex_uy - uy) < 2.0:
                        is_dup = True
                        break
                if is_dup: continue
                parsed_points.append((ux, uy))

                # --- 核心：坐标系转换 (将像素转换为真实 Map 系物理米的坐标) ---
                origin_ux, origin_uy = self.origin_pos
                dx = ux - origin_ux
                dy = origin_uy - uy # y轴翻转
                
                real_x = (dx * math.cos(self.axis_angle) + dy * math.sin(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                real_y = (-dx * math.sin(self.axis_angle) + dy * math.cos(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                
                # 装载到导出字典中
                marker_type = "QR" if mt == 0 else "Baby"
                result_data[marker_type].append({
                    "real_x_meters": round(real_x, 3), 
                    "real_y_meters": round(real_y, 3)
                })
                success_count += 1
                
            except Exception:
                error_count += 1
                continue

        if success_count == 0:
            messagebox.showwarning("解析失败", "未能成功解析任何有效坐标，请检查输入格式！")
            return

        # 触发导出弹窗
        filepath = filedialog.asksaveasfilename(
            title="保存解析结果", 
            defaultextension=".json", 
            filetypes=[("JSON Files", "*.json")],
            initialfile="markers_batch.json"
        )
        
        if filepath:
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(result_data, f, indent=4, ensure_ascii=False)
                messagebox.showinfo("成功", f"解析成功: {success_count} 条\n异常跳过: {error_count} 条\n\n文件已保存至:\n{filepath}")
            except Exception as e:
                messagebox.showerror("保存失败", str(e))

if __name__ == "__main__":
    root = tk.Tk()
    app = BatchMarkApp(root)
    root.mainloop()
