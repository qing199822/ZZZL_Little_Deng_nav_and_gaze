import tkinter as tk
from tkinter import messagebox, filedialog
import os
import json
import csv
import math
import pos_note  # 导入源文件

class EnhancedMapApp(pos_note.MapApp):
    def __init__(self, root):
        super().__init__(root)
        self.root.title("二维地图工具 V16 (双向导入导出+全能修改)")

        # 1. 隐藏旧版的所有顶栏 UI
        self.config_frame.pack_forget()
        self.mark_frame.pack_forget()
        self.info_label.pack_forget()

        # 2. 建立全新的极简顶栏
        self.top_bar = tk.Frame(self.root, pady=5)
        self.top_bar.pack(fill=tk.X, before=self.canvas_frame)

        # 3. 核心功能按钮
        self.btn_clear = tk.Button(self.top_bar, text="🧹 一键清理", bg="#ffcccb", font=("Arial", 10, "bold"), command=self.show_clear_menu)
        self.btn_clear.pack(side=tk.LEFT, padx=20)

        # 新增：导入按钮
        tk.Button(self.top_bar, text="📥 导入标点数据", bg="#ffe4b5", font=("Arial", 10, "bold"), command=self.import_data).pack(side=tk.RIGHT, padx=10)
        tk.Button(self.top_bar, text="📤 导出标点数据", bg="#add8e6", font=("Arial", 10, "bold"), command=self.export_data).pack(side=tk.RIGHT, padx=10)

        # 添加状态变量
        self.rotating_waypoint = None
        self.is_new_waypoint = False  # 专门用来区分是否是“刚刚新建、还没定方向”的路点

        # 4. 启动时自动加载地图并进入标点模式
        self.root.after(100, self.auto_load_aggressive_map)

    def auto_load_aggressive_map(self):
        """静默自动加载同级目录下的 map_layout_aggressive.json"""
        config_path = os.path.join(os.path.dirname(__file__), "map_layout_aggressive.json")
        if not os.path.exists(config_path):
            messagebox.showerror("错误", f"未找到配置文件:\n{config_path}\n请先确保文件存在！")
            return
        
        try:
            with open(config_path, 'r') as f:
                ld = json.load(f)
            self.removed_cells.clear()
            for col, row in ld.get("removed_cells", []):
                if (col, row) in self.cells:
                    self.canvas.itemconfig(self.cells[(col, row)], fill="")
                    self.removed_cells.append((col, row))
            for col, row in ld.get("unpassable_cells", []): self.set_unpassable(col, row, True)
            for b in ld.get("baffles", []): self.set_baffle(tuple(tuple(p) for p in b), True)
            for sl in ld.get("split_lines", []): self.add_split_line(sl["col"], sl["row"], sl["orientation"])
            
            origin_data = ld.get("origin_pos")
            if origin_data:
                self.origin_pos = tuple(origin_data)
                self.axis_angle = ld.get("axis_angle", 0.0)
            
            self.mode = "MARKING"
            self.render_map_boundaries()
            self.draw_axes()
            self.root.title(f"二维地图工具 - 已加载: map_layout_aggressive.json")
        except Exception as e:
            messagebox.showerror("错误", f"加载地图失败: {e}")

    # ==========================
    # 一键清理模块
    # ==========================
    def show_clear_menu(self):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="🗑️ 仅清除 路点 (Waypoints)", command=lambda: self.execute_clear("Waypoint"))
        menu.add_command(label="🗑️ 仅清除 二维码 (QR)", command=lambda: self.execute_clear("QR"))
        menu.add_command(label="🗑️ 仅清除 宝宝 (Baby)", command=lambda: self.execute_clear("Baby"))
        menu.add_separator()
        menu.add_command(label="💣 清除上述 所有标点", command=lambda: self.execute_clear("ALL"))
        
        x = self.btn_clear.winfo_rootx()
        y = self.btn_clear.winfo_rooty() + self.btn_clear.winfo_height()
        menu.tk_popup(x, y)

    def execute_clear(self, target):
        if target in ["QR", "Baby", "ALL"]:
            to_delete = [m_id for m_id, info in self.markers.items() if info['type'] == target or target == "ALL"]
            for m_id in to_delete:
                self.canvas.delete(m_id)
                del self.markers[m_id]
                
        if target in ["Waypoint", "ALL"]:
            for wp in self.waypoints:
                for uid in wp['ui_ids']: self.canvas.delete(uid)
            self.waypoints.clear()
            self.redraw_path_lines()

    # ==========================
    # 核心拦截：连招点击逻辑 (两段式路点布置)
    # ==========================
    def on_left_press(self, event):
        """左键负责：1. 放下位置 2. 确认旋转"""
        if self.mode == "MOVING" and self.moving_item:
            if self.moving_type == "waypoint" and self.is_new_waypoint:
                self.mode = "ROTATING_WAYPOINT"
                self.rotating_waypoint = self.moving_item
                self.moving_item = None
                self.moving_type = None
                self.is_new_waypoint = False 
            else:
                self.mode = "MARKING"
                self.moving_item = None
                self.moving_type = None
                
        elif self.mode == "ROTATING_WAYPOINT" and self.rotating_waypoint:
            self.mode = "MARKING"
            self.rotating_waypoint = None
            self.redraw_path_lines()
            
        elif self.mode == "ROTATING_AXIS":
            self.mode = "MARKING"

    def on_mouse_move(self, event):
        """扩展鼠标移动：支持跟随和旋转路点"""
        super().on_mouse_move(event)
        if self.mode == "ROTATING_WAYPOINT" and self.rotating_waypoint:
            cx, cy = self.get_canvas_coords(event)
            wp = self.rotating_waypoint
            z = self.zoom_factor
            wp_cx, wp_cy = wp['ux'] * z, wp['uy'] * z
            dx = cx - wp_cx
            dy = wp_cy - cy
            if math.hypot(dx, dy) > 2:
                wp['yaw'] = math.atan2(dy, dx)
            
            arrow_len = pos_note.BASE_ARROW_LEN * z
            ax = wp_cx + arrow_len * math.cos(wp['yaw'])
            ay = wp_cy - arrow_len * math.sin(wp['yaw'])
            self.canvas.coords(wp['ui_ids'][0], wp_cx, wp_cy, ax, ay)

    def on_right_click(self, event):
        """全面接管右键"""
        if self.mode not in ["MARKING", "MOVING"]: return
        
        cx, cy = self.get_canvas_coords(event)
        ux, uy = self.get_unscaled_coords(cx, cy)
        col, row = int(ux // pos_note.CELL_SIZE), int(uy // pos_note.CELL_SIZE)

        # 1. 碰撞检测
        hit_item, hit_type = None, None
        for m_id, info in self.markers.items():
            if math.hypot(info['ux'] - ux, info['uy'] - uy) < 15:
                hit_item, hit_type = m_id, 'marker'
                break
        if not hit_item:
            for wp in self.waypoints:
                if math.hypot(wp['ux'] - ux, wp['uy'] - uy) < 20:
                    hit_item, hit_type = wp, 'waypoint'
                    break

        hit_edge = None
        margin = 12 / self.zoom_factor 
        if -margin <= ux <= pos_note.COLS * pos_note.CELL_SIZE + margin and -margin <= uy <= pos_note.ROWS * pos_note.CELL_SIZE + margin:
            ce = max(0, min(pos_note.COLS - 1, int(ux // pos_note.CELL_SIZE)))
            re = max(0, min(pos_note.ROWS - 1, int(uy // pos_note.CELL_SIZE)))
            edges_dists = [
                ('top', abs(uy - re * pos_note.CELL_SIZE), ((ce*pos_note.CELL_SIZE, re*pos_note.CELL_SIZE), ((ce+1)*pos_note.CELL_SIZE, re*pos_note.CELL_SIZE))),
                ('bottom', abs(uy - (re + 1) * pos_note.CELL_SIZE), ((ce*pos_note.CELL_SIZE, (re+1)*pos_note.CELL_SIZE), ((ce+1)*pos_note.CELL_SIZE, (re+1)*pos_note.CELL_SIZE))),
                ('left', abs(ux - ce * pos_note.CELL_SIZE), ((ce*pos_note.CELL_SIZE, re*pos_note.CELL_SIZE), (ce*pos_note.CELL_SIZE, (re+1)*pos_note.CELL_SIZE))),
                ('right', abs(ux - (ce + 1) * pos_note.CELL_SIZE), (((ce+1)*pos_note.CELL_SIZE, re*pos_note.CELL_SIZE), ((ce+1)*pos_note.CELL_SIZE, (re+1)*pos_note.CELL_SIZE)))
            ]
            min_e = min(edges_dists, key=lambda x: x[1])
            if min_e[1] < margin: hit_edge = tuple(sorted(min_e[2]))

        # 2. 构建右键菜单
        menu = tk.Menu(self.root, tearoff=0)

        if hit_item:
            menu.add_command(label="✋ 移动该标记", command=lambda: self.start_move(hit_type, hit_item))
            if hit_type == 'waypoint':
                menu.add_command(label="🔄 旋转该路点方向", command=lambda: self.start_rotate_waypoint(hit_item))
            menu.add_command(label="❌ 删除该标记", command=lambda: self.delete_item(hit_type, hit_item))
            
        else:
            menu.add_command(label="📌 新建 [二维码] (跟随鼠标)", command=lambda: self.add_marker_sticky("QR", cx, cy, ux, uy))
            menu.add_command(label="📌 新建 [宝宝] (跟随鼠标)", command=lambda: self.add_marker_sticky("Baby", cx, cy, ux, uy))
            menu.add_command(label="🚩 新建 [路点] (单击定位 -> 移动瞄准 -> 单击确认)", command=lambda: self.add_waypoint_sticky(cx, cy, ux, uy))
            menu.add_separator()
            
            if hit_edge:
                if hit_edge in self.baffles:
                    menu.add_command(label="➖ 取消边墙 (挡板)", command=lambda: self.set_baffle(hit_edge, False))
                else:
                    menu.add_command(label="🚧 设置边墙 (挡板)", command=lambda: self.set_baffle(hit_edge, True))
                menu.add_separator()
                
            if 0 <= col < pos_note.COLS and 0 <= row < pos_note.ROWS and (col, row) not in self.removed_cells:
                if (col, row) in self.unpassable_cells:
                    menu.add_command(label="🟢 取消 [不可过区域]", command=lambda: self.set_unpassable(col, row, False))
                else:
                    menu.add_command(label="🔴 设为 [不可过区域]", command=lambda: self.set_unpassable(col, row, True))
                    
                if (col, row) in self.split_lines:
                    menu.add_command(label="➖ 删除 [分割线]", command=lambda: self.remove_split_line(col, row))
                    menu.add_command(label="🔄 旋转 [分割线]", command=lambda: self.rotate_split_line(col, row))
                else:
                    menu.add_command(label="✂️ 设置 [分割线]", command=lambda: self.add_split_line(col, row))

        if menu.index("end") is not None:
            menu.tk_popup(event.x_root, event.y_root)

    def add_marker_sticky(self, item_type, cx, cy, ux, uy):
        self.current_item_type.set(item_type)
        color = "blue" if item_type == "QR" else "magenta"
        r = pos_note.BASE_MARKER_RADIUS * self.zoom_factor
        
        m_id = self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline="black", tags="marker")
        self.markers[m_id] = {'type': item_type, 'ux': ux, 'uy': uy}
        self.reorder_layers()
        self.start_move('marker', m_id)

    def add_waypoint_sticky(self, cx, cy, ux, uy):
        z = self.zoom_factor
        yaw = self.axis_angle 
        arrow_len = pos_note.BASE_ARROW_LEN * z
        ax = cx + arrow_len * math.cos(yaw)
        ay = cy - arrow_len * math.sin(yaw)
        
        shape = (pos_note.BASE_ARROW_SHAPE[0]*z, pos_note.BASE_ARROW_SHAPE[1]*z, pos_note.BASE_ARROW_SHAPE[2]*z)
        line_id = self.canvas.create_line(cx, cy, ax, ay, arrow=tk.LAST, fill="green", width=pos_note.BASE_LINE_WIDTH, arrowshape=shape, tags="waypoint")
        font_wp = ("Arial", max(6, int(12 * z)), "bold")
        seq_num = len(self.waypoints)
        text_id = self.canvas.create_text(cx + 15*z, cy + 20*z, text=str(seq_num), fill="darkred", font=font_wp, tags="waypoint")
        
        wp = {'id': seq_num, 'ux': ux, 'uy': uy, 'yaw': yaw, 'ui_ids': [line_id, text_id]}
        self.waypoints.append(wp)
        self.redraw_path_lines()

        self.is_new_waypoint = True
        self.start_move('waypoint', wp)

    def start_rotate_waypoint(self, wp):
        self.mode = "ROTATING_WAYPOINT"
        self.rotating_waypoint = wp

    # ==========================
    # 新增：独立导入数据模块
    # ==========================
    def import_data(self):
        if not self.origin_pos:
            messagebox.showwarning("提示", "请确保地图配置已加载并拥有坐标原点！")
            return
            
        dialog = tk.Toplevel(self.root)
        dialog.title("导入数据中心")
        dialog.geometry("320x150")
        dialog.attributes("-topmost", True)

        tk.Button(dialog, text="🔵 载入 标记点数据 (.json)", bg="#ffe4b5", font=("Arial", 10), 
                  command=lambda: self._import_markers_dialog(dialog)).pack(pady=15, fill=tk.X, padx=30)

        tk.Button(dialog, text="🛤️ 载入 巡逻路点 (.csv)", bg="#add8e6", font=("Arial", 10), 
                  command=lambda: self._import_csv_dialog(dialog)).pack(pady=5, fill=tk.X, padx=30)

    def _import_markers_dialog(self, dialog):
        filepath = filedialog.askopenfilename(title="选择标记点文件", filetypes=[("JSON Files", "*.json")])
        if filepath:
            origin_ux, origin_uy = self.origin_pos
            z = self.zoom_factor
            count = 0
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for m_type in ["QR", "Baby"]:
                        for item in data.get(m_type, []):
                            # 反向矩阵运算：物理坐标 -> 像素坐标
                            rx = item["real_x_meters"]
                            ry = item["real_y_meters"]
                            rot_x = rx / pos_note.METERS_PER_PIXEL
                            rot_y = ry / pos_note.METERS_PER_PIXEL
                            
                            dx = rot_x * math.cos(self.axis_angle) - rot_y * math.sin(self.axis_angle)
                            dy = rot_x * math.sin(self.axis_angle) + rot_y * math.cos(self.axis_angle)
                            
                            ux = origin_ux + dx
                            uy = origin_uy - dy
                            
                            # 渲染UI
                            cx, cy = ux * z, uy * z
                            color = "blue" if m_type == "QR" else "magenta"
                            r = pos_note.BASE_MARKER_RADIUS * z
                            m_id = self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline="black", tags="marker")
                            self.markers[m_id] = {'type': m_type, 'ux': ux, 'uy': uy}
                            count += 1
                self.reorder_layers()
                messagebox.showinfo("成功", f"成功导入 {count} 个标记点！")
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("导入失败", f"文件解析错误:\n{e}")

    def _import_csv_dialog(self, dialog):
        filepath = filedialog.askopenfilename(title="选择路点文件", filetypes=[("CSV Files", "*.csv")])
        if filepath:
            origin_ux, origin_uy = self.origin_pos
            z = self.zoom_factor
            count = 0
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        # 反向计算位置
                        rx = float(row['pose_x'])
                        ry = float(row['pose_y'])
                        rot_x = rx / pos_note.METERS_PER_PIXEL
                        rot_y = ry / pos_note.METERS_PER_PIXEL
                        dx = rot_x * math.cos(self.axis_angle) - rot_y * math.sin(self.axis_angle)
                        dy = rot_x * math.sin(self.axis_angle) + rot_y * math.cos(self.axis_angle)
                        ux = origin_ux + dx
                        uy = origin_uy - dy
                        
                        # 反向计算角度
                        yaw_real = self.quat_to_yaw(float(row['rot_x']), float(row['rot_y']), float(row['rot_z']), float(row['rot_w']))
                        yaw = yaw_real + self.axis_angle
                        
                        # 渲染 UI
                        cx, cy = ux * z, uy * z
                        arrow_len = pos_note.BASE_ARROW_LEN * z
                        ax = cx + arrow_len * math.cos(yaw)
                        ay = cy - arrow_len * math.sin(yaw)
                        
                        shape = (pos_note.BASE_ARROW_SHAPE[0]*z, pos_note.BASE_ARROW_SHAPE[1]*z, pos_note.BASE_ARROW_SHAPE[2]*z)
                        line_id = self.canvas.create_line(cx, cy, ax, ay, arrow=tk.LAST, fill="green", width=pos_note.BASE_LINE_WIDTH, arrowshape=shape, tags="waypoint")
                        font_wp = ("Arial", max(6, int(12 * z)), "bold")
                        seq_num = len(self.waypoints)
                        text_id = self.canvas.create_text(cx + 15*z, cy + 20*z, text=str(seq_num), fill="darkred", font=font_wp, tags="waypoint")
                        
                        self.waypoints.append({'id': seq_num, 'ux': ux, 'uy': uy, 'yaw': yaw, 'ui_ids': [line_id, text_id]})
                        count += 1
                self.redraw_path_lines()
                messagebox.showinfo("成功", f"成功导入 {count} 个路点！")
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("导入失败", f"文件解析错误:\n{e}")

    # ==========================
    # 导出重写
    # ==========================
    def export_data(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("导出数据中心")
        dialog.geometry("320x150")
        dialog.attributes("-topmost", True)

        tk.Button(dialog, text="🔵 导出标记点数据 (.json)", bg="#ffe4b5", font=("Arial", 10), 
                  command=lambda: self._export_markers_dialog(dialog)).pack(pady=15, fill=tk.X, padx=30)

        tk.Button(dialog, text="🛤️ 导出巡逻路点 (.csv)", bg="#add8e6", font=("Arial", 10), 
                  command=lambda: self._export_csv_dialog(dialog)).pack(pady=5, fill=tk.X, padx=30)

    def _export_markers_dialog(self, dialog):
        filepath = filedialog.asksaveasfilename(title="保存标记点", defaultextension=".json", initialfile="markers.json")
        if filepath:
            origin_ux, origin_uy = self.origin_pos
            data = {"QR": [], "Baby": []}
            for m_id, marker_info in self.markers.items():
                dx, dy = marker_info['ux'] - origin_ux, origin_uy - marker_info['uy']
                rx = (dx * math.cos(self.axis_angle) + dy * math.sin(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                ry = (-dx * math.sin(self.axis_angle) + dy * math.cos(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                data[marker_info['type']].append({"real_x_meters": round(rx, 3), "real_y_meters": round(ry, 3)})
            with open(filepath, 'w', encoding='utf-8') as f: json.dump(data, f, indent=4)
            messagebox.showinfo("成功", "标记点已导出")
            dialog.destroy()

    def _export_csv_dialog(self, dialog):
        filepath = filedialog.asksaveasfilename(title="保存路点", defaultextension=".csv", initialfile="patrol.csv")
        if filepath:
            origin_ux, origin_uy = self.origin_pos
            headers = ['id', 'pose_x', 'pose_y', 'pose_z', 'rot_x', 'rot_y', 'rot_z', 'rot_w', 'command', '']
            with open(filepath, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f); writer.writerow(headers)
                for wp in self.waypoints:
                    dx, dy = wp['ux'] - origin_ux, origin_uy - wp['uy']
                    rx = (dx * math.cos(self.axis_angle) + dy * math.sin(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                    ry = (-dx * math.sin(self.axis_angle) + dy * math.cos(self.axis_angle)) * pos_note.METERS_PER_PIXEL
                    yr = (wp['yaw'] - self.axis_angle + math.pi) % (2 * math.pi) - math.pi 
                    qx, qy, qz, qw = self.euler_to_quat(yr)
                    writer.writerow([wp['id'], round(rx, 5), round(ry, 5), 0.0, round(qx,5), round(qy,5), round(qz,5), round(qw,5), '', ''])
            messagebox.showinfo("成功", "路点已导出")
            dialog.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = EnhancedMapApp(root)
    root.mainloop()
