import tkinter as tk
from tkinter import filedialog, messagebox
import json
import math
import os
import csv

# 常量设置
COLS = 7
ROWS = 8
CELL_SIZE = 80  
SCALE = 1.2     
METERS_PER_PIXEL = SCALE / CELL_SIZE  
CONFIG_FILENAME = "map_layout.json" 

# UI尺寸基础设置
BASE_MARKER_RADIUS = 8      
BASE_ARROW_LEN = 50         
BASE_ARROW_SHAPE = (16, 20, 6) 
BASE_LINE_WIDTH = 3         

class MapApp:
    def __init__(self, root):
        self.root = root
        self.root.title("二维地图坐标与 ROS2 路点生成工具 V12 (终极完全体)")
        
        self.zoom_factor = 1.0   
        self.axis_angle = 0.0    
        
        self.mode = "MAP_BUILD"  
        self.cells = {}          
        self.removed_cells = []  
        self.unpassable_cells = set() 
        self.unpassable_ui = {}       
        
        # 挡板系统
        self.baffles = set()     
        self.baffles_ui = {}     

        # 分割线系统 (新增)
        self.split_lines = {}    # {(col, row): orientation}  0为横向，1为纵向
        self.split_lines_ui = {} # {(col, row): line_id}

        # 地图原点精确坐标 (任意位置)
        self.origin_pos = None  
        self.axes_ids = []       
        
        self.markers = {}        
        self.waypoints = []      
        
        self.is_dragging = False
        self.drag_start_canvas = (0, 0)
        self.drag_start_unscaled = (0, 0)
        self.temp_arrow_id = None
        
        self.moving_item = None  
        self.moving_type = None  

        self.current_item_type = tk.StringVar(value="QR") 

        self.setup_ui()
        self.draw_grid()

    def setup_ui(self):
        top_frame = tk.Frame(self.root, pady=5)
        top_frame.pack(fill=tk.X)

        self.info_label = tk.Label(top_frame, text="【模式1 - 建立地图】 左键删除格子，右键空白处恢复格子。滚轮缩放，中键平移", font=("Arial", 11, "bold"), fg="blue")
        self.info_label.pack()

        self.config_frame = tk.Frame(self.root)
        self.config_frame.pack(fill=tk.X, pady=5)
        tk.Button(self.config_frame, text="💾 保存地图配置", command=self.save_map_config).pack(side=tk.LEFT, padx=20)
        tk.Button(self.config_frame, text="📂 加载地图配置", command=self.load_map_config).pack(side=tk.LEFT, padx=5)
        self.btn_generate = tk.Button(self.config_frame, text="✅ 生成地图 (进入标点模式)", bg="#c1ffc1", command=self.finish_map_building)
        self.btn_generate.pack(side=tk.RIGHT, padx=20)

        self.mark_frame = tk.Frame(self.root)
        tk.Radiobutton(self.mark_frame, text="二维码 (蓝色)", variable=self.current_item_type, value="QR", fg="blue").pack(side=tk.LEFT, padx=5)
        tk.Radiobutton(self.mark_frame, text="宝宝 (粉色)", variable=self.current_item_type, value="Baby", fg="magenta").pack(side=tk.LEFT, padx=5)
        tk.Radiobutton(self.mark_frame, text="路点 (绿色箭头)", variable=self.current_item_type, value="Waypoint", fg="green", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=5)
        
        tk.Button(self.mark_frame, text="📥 载入标点数据", command=self.import_data, bg="#ffe4b5").pack(side=tk.RIGHT, padx=5)
        tk.Button(self.mark_frame, text="📤 导出数据 (自动存地图)", command=self.export_data, bg="#add8e6").pack(side=tk.RIGHT, padx=20)

        self.canvas_frame = tk.Frame(self.root)
        self.canvas_frame.pack(padx=20, pady=20)
        canvas_width = COLS * CELL_SIZE
        canvas_height = ROWS * CELL_SIZE
        self.canvas = tk.Canvas(self.canvas_frame, width=canvas_width, height=canvas_height, bg="#e0e0e0", cursor="crosshair")
        self.canvas.pack()

        self.canvas.bind("<ButtonPress-1>", self.on_left_press)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<Motion>", self.on_mouse_move) 
        
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)       
        self.canvas.bind("<Button-4>", self.on_linux_scroll_up)     
        self.canvas.bind("<Button-5>", self.on_linux_scroll_down)   
        
        self.canvas.bind("<ButtonPress-2>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B2-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))

    # --- 坐标转换与几何计算 ---
    def get_canvas_coords(self, event):
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        
    def get_unscaled_coords(self, cx, cy):
        return cx / self.zoom_factor, cy / self.zoom_factor

    def get_ray_intersection_length(self, cx, cy, angle):
        z = self.zoom_factor
        w = COLS * CELL_SIZE * z
        h = ROWS * CELL_SIZE * z
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        ts = []
        if abs(cos_a) > 1e-5:
            if cos_a > 0: ts.append((w - cx) / cos_a)
            else: ts.append((0 - cx) / cos_a)
        if abs(sin_a) > 1e-5:
            if sin_a > 0: ts.append((cy - 0) / sin_a)
            else: ts.append((cy - h) / sin_a)
        valid_ts = [t for t in ts if t > 0.1]
        return min(valid_ts) if valid_ts else 2000

    # --- 缩放与绘制 ---
    def on_mouse_wheel(self, event):
        factor = 1.1 if event.delta > 0 else (1.0 / 1.1)
        self.apply_zoom(factor)
    def on_linux_scroll_up(self, event): self.apply_zoom(1.1)
    def on_linux_scroll_down(self, event): self.apply_zoom(1.0 / 1.1)

    def apply_zoom(self, factor):
        new_zoom = self.zoom_factor * factor
        if new_zoom < 0.3 or new_zoom > 4.0: return 
        self.zoom_factor = new_zoom
        self.canvas.scale("all", 0, 0, factor, factor)
        
        z = self.zoom_factor
        shape = (BASE_ARROW_SHAPE[0]*z, BASE_ARROW_SHAPE[1]*z, BASE_ARROW_SHAPE[2]*z)
        font_wp = ("Arial", max(6, int(12 * z)), "bold")
        
        for wp in self.waypoints:
            self.canvas.itemconfig(wp['ui_ids'][0], arrowshape=shape)
            self.canvas.itemconfig(wp['ui_ids'][1], font=font_wp)
            
        if self.origin_pos:
            self.draw_axes() 
                
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def draw_grid(self):
        for row in range(ROWS):
            for col in range(COLS):
                x1, y1 = col * CELL_SIZE, row * CELL_SIZE
                self.cells[(col, row)] = self.canvas.create_rectangle(x1, y1, x1+CELL_SIZE, y1+CELL_SIZE, fill="white", outline="black", tags="grid")

    def reorder_layers(self):
        self.canvas.tag_lower("grid")               
        self.canvas.tag_raise("boundary")           
        self.canvas.tag_raise("unpassable")         
        self.canvas.tag_raise("baffle")             
        self.canvas.tag_raise("split_line")         # 提升分割线图层
        self.canvas.tag_raise("path_line")          
        self.canvas.tag_raise("axis")               
        self.canvas.tag_raise("waypoint")           
        self.canvas.tag_raise("marker")             

    # --- 金色地图边界核心绘制 ---
    def render_map_boundaries(self):
        self.canvas.delete("boundary")
        for (c, r), rect_id in self.cells.items(): 
            self.canvas.itemconfig(rect_id, outline="") 

        edge_counts = {}
        for r in range(ROWS):
            for c in range(COLS):
                if (c, r) not in self.removed_cells:
                    x, y = c * CELL_SIZE, r * CELL_SIZE
                    edges = [((x, y), (x+CELL_SIZE, y)), ((x+CELL_SIZE, y), (x+CELL_SIZE, y+CELL_SIZE)),
                             ((x, y+CELL_SIZE), (x+CELL_SIZE, y+CELL_SIZE)), ((x, y), (x, y+CELL_SIZE))]
                    for p1, p2 in edges: 
                        norm_e = tuple(sorted((p1, p2)))
                        edge_counts[norm_e] = edge_counts.get(norm_e, 0) + 1
        
        z = self.zoom_factor
        for ((x1,y1), (x2,y2)), count in edge_counts.items():
            if count == 2:
                self.canvas.create_line(x1*z, y1*z, x2*z, y2*z, fill="gold", width=2, tags="boundary")
            elif count == 1:
                self.canvas.create_line(x1*z, y1*z, x2*z, y2*z, fill="black", width=4, tags="boundary")
                
        self.reorder_layers()

    def draw_axes(self):
        for ax in self.axes_ids: self.canvas.delete(ax)
        if not self.origin_pos: return

        z = self.zoom_factor
        ux, uy = self.origin_pos
        cx, cy = ux * z, uy * z
        theta = self.axis_angle

        L_x = self.get_ray_intersection_length(cx, cy, theta)
        xx = cx + L_x * math.cos(theta)
        xy = cy - L_x * math.sin(theta)
        
        L_y = self.get_ray_intersection_length(cx, cy, theta + math.pi / 2)
        yx = cx + L_y * math.cos(theta + math.pi / 2)
        yy = cy - L_y * math.sin(theta + math.pi / 2)
        
        font_ax = ("Arial", max(6, int(11*z)), "bold")
        margin = 15 * z
        tx_x = cx + (L_x - margin) * math.cos(theta)
        tx_y = cy - (L_x - margin) * math.sin(theta)
        ty_x = cx + (L_y - margin) * math.cos(theta + math.pi / 2)
        ty_y = cy - (L_y - margin) * math.sin(theta + math.pi / 2)
        
        self.axes_ids = [
            self.canvas.create_line(cx, cy, xx, xy, arrow=tk.LAST, fill="#FF4444", width=3, tags="axis"),
            self.canvas.create_text(tx_x, tx_y, text="X", fill="#FF4444", tags="axis", font=font_ax),
            self.canvas.create_line(cx, cy, yx, yy, arrow=tk.LAST, fill="#44CC44", width=3, tags="axis"),
            self.canvas.create_text(ty_x, ty_y, text="Y", fill="#44CC44", tags="axis", font=font_ax),
            self.canvas.create_text(cx - 20*z, cy + 20*z, text="(0,0)", fill="#666666", tags="axis", font=("Arial", max(6, int(10*z))))
        ]
        self.reorder_layers()

    # --- 鼠标事件核心逻辑 ---
    def on_left_press(self, event):
        # 如果处于移动目标或旋转坐标轴模式，左键点击直接视为“确定操作”，并返回普通标点模式
        if self.mode in ["MOVING", "ROTATING_AXIS"]:
            self.mode = "MARKING"
            self.moving_item = None
            self.moving_type = None
            self.info_label.config(text="【模式2 - 标点】左键新建，右键呼出菜单(支持操作格子边缘)", fg="green")
            return

        cx, cy = self.get_canvas_coords(event)
        ux, uy = self.get_unscaled_coords(cx, cy)
        col, row = int(ux // CELL_SIZE), int(uy // CELL_SIZE)
        
        if col < 0 or col >= COLS or row < 0 or row >= ROWS: return

        if self.mode == "MAP_BUILD":
            if (col, row) not in self.removed_cells:
                self.canvas.itemconfig(self.cells[(col, row)], fill="") 
                self.removed_cells.append((col, row))
                if (col, row) in self.unpassable_cells:
                    self.set_unpassable(col, row, False)
        
        elif self.mode == "SET_ORIGIN":
            # 记录任意的点击位置
            self.set_origin(ux, uy)
            
        elif self.mode == "MARKING":
            item_type = self.current_item_type.get()
            if (col, row) not in self.removed_cells:
                if item_type in ["QR", "Baby"]:
                    self.add_marker(cx, cy, ux, uy)
                elif item_type == "Waypoint":
                    self.is_dragging = True
                    self.drag_start_canvas = (cx, cy)
                    self.drag_start_unscaled = (ux, uy)

    def on_mouse_drag(self, event):
        if not self.is_dragging or self.mode != "MARKING": return
        cx, cy = self.get_canvas_coords(event)
        if self.temp_arrow_id:
            self.canvas.delete(self.temp_arrow_id)
        self.temp_arrow_id = self.canvas.create_line(
            self.drag_start_canvas[0], self.drag_start_canvas[1], cx, cy,
            arrow=tk.LAST, fill="orange", dash=(4,2), width=1
        )

    def on_left_release(self, event):
        if not self.is_dragging or self.mode != "MARKING": return
        self.is_dragging = False
        if self.temp_arrow_id:
            self.canvas.delete(self.temp_arrow_id)
            self.temp_arrow_id = None
        
        cx, cy = self.get_canvas_coords(event)
        dx = cx - self.drag_start_canvas[0]
        dy = self.drag_start_canvas[1] - cy 
        yaw = math.atan2(dy, dx) if math.hypot(dx, dy) > 5 else 0.0
        
        z = self.zoom_factor
        arrow_len = BASE_ARROW_LEN * z
        ax = self.drag_start_canvas[0] + arrow_len * math.cos(yaw)
        ay = self.drag_start_canvas[1] - arrow_len * math.sin(yaw)
        
        shape = (BASE_ARROW_SHAPE[0]*z, BASE_ARROW_SHAPE[1]*z, BASE_ARROW_SHAPE[2]*z)
        line_id = self.canvas.create_line(self.drag_start_canvas[0], self.drag_start_canvas[1], ax, ay, arrow=tk.LAST, fill="green", width=BASE_LINE_WIDTH, arrowshape=shape, tags="waypoint")
        font_wp = ("Arial", max(6, int(12 * z)), "bold")
        seq_num = len(self.waypoints)
        text_id = self.canvas.create_text(self.drag_start_canvas[0] + 15*z, self.drag_start_canvas[1] + 20*z, text=str(seq_num), fill="darkred", font=font_wp, tags="waypoint")
        
        wp = {'id': seq_num, 'ux': self.drag_start_unscaled[0], 'uy': self.drag_start_unscaled[1], 'yaw': yaw, 'ui_ids': [line_id, text_id]}
        self.waypoints.append(wp)
        self.redraw_path_lines()

    def on_mouse_move(self, event):
        cx, cy = self.get_canvas_coords(event)
        
        if self.mode == "ROTATING_AXIS":
            z = self.zoom_factor
            ox = self.origin_pos[0] * z
            oy = self.origin_pos[1] * z
            dx = cx - ox
            dy = oy - cy 
            self.axis_angle = math.atan2(dy, dx)
            self.draw_axes()
            return
            
        if self.mode != "MOVING" or not self.moving_item: return
        ux, uy = self.get_unscaled_coords(cx, cy)
        z = self.zoom_factor
        
        if self.moving_type == 'marker':
            m_id = self.moving_item
            # 【修复点】：增加安全防呆检测，防止在 Linux 下多线程/事件冲突导致的 KeyError
            if m_id not in self.markers:
                self.mode = "MARKING"
                self.moving_item = None
                return
                
            r = BASE_MARKER_RADIUS * z
            self.canvas.coords(m_id, cx-r, cy-r, cx+r, cy+r)
            self.markers[m_id]['ux'] = ux
            self.markers[m_id]['uy'] = uy
            
        elif self.moving_type == 'waypoint':
            wp = self.moving_item
            # 【修复点】：同步为路点增加安全检测
            if wp not in self.waypoints:
                self.mode = "MARKING"
                self.moving_item = None
                return
                
            wp['ux'], wp['uy'] = ux, uy
            arrow_len = BASE_ARROW_LEN * z
            ax = cx + arrow_len * math.cos(wp['yaw'])
            ay = cy - arrow_len * math.sin(wp['yaw'])
            self.canvas.coords(wp['ui_ids'][0], cx, cy, ax, ay)
            self.canvas.coords(wp['ui_ids'][1], cx + 15*z, cy + 20*z)
            self.redraw_path_lines()

    def on_right_click(self, event):
        cx, cy = self.get_canvas_coords(event)
        ux, uy = self.get_unscaled_coords(cx, cy)
        col, row = int(ux // CELL_SIZE), int(uy // CELL_SIZE)

        if self.mode == "MAP_BUILD":
            if (col, row) in self.removed_cells:
                menu = tk.Menu(self.root, tearoff=0)
                menu.add_command(label="➕ 恢复此格子", command=lambda: self.restore_cell(col, row))
                # 修复 BUG：使用 tk_popup 保证点击其他区域自动关闭菜单
                menu.tk_popup(event.x_root, event.y_root)
            return

        if self.mode == "ROTATING_AXIS":
            self.mode = "MARKING"
            self.info_label.config(text="【模式2 - 标点】左键新建，右键呼出菜单(支持操作格子边缘)", fg="green")
            return
            
        if self.mode not in ["MARKING", "MOVING"]: return
        
        # 1. 检测目标碰撞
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
                    
        # 2. 检测坐标轴碰撞
        overlap_items = self.canvas.find_overlapping(cx-8, cy-8, cx+8, cy+8)
        hit_axis = any("axis" in self.canvas.gettags(item) for item in overlap_items)
        
        # 3. 检测方格边缘碰撞
        hit_edge = None
        margin = 12 / self.zoom_factor # 吸附距离容差
        if -margin <= ux <= COLS * CELL_SIZE + margin and -margin <= uy <= ROWS * CELL_SIZE + margin:
            ce = max(0, min(COLS - 1, int(ux // CELL_SIZE)))
            re = max(0, min(ROWS - 1, int(uy // CELL_SIZE)))
            edges_dists = [
                ('top', abs(uy - re * CELL_SIZE), ((ce*CELL_SIZE, re*CELL_SIZE), ((ce+1)*CELL_SIZE, re*CELL_SIZE))),
                ('bottom', abs(uy - (re + 1) * CELL_SIZE), ((ce*CELL_SIZE, (re+1)*CELL_SIZE), ((ce+1)*CELL_SIZE, (re+1)*CELL_SIZE))),
                ('left', abs(ux - ce * CELL_SIZE), ((ce*CELL_SIZE, re*CELL_SIZE), (ce*CELL_SIZE, (re+1)*CELL_SIZE))),
                ('right', abs(ux - (ce + 1) * CELL_SIZE), (((ce+1)*CELL_SIZE, re*CELL_SIZE), ((ce+1)*CELL_SIZE, (re+1)*CELL_SIZE)))
            ]
            min_e = min(edges_dists, key=lambda x: x[1])
            if min_e[1] < margin:
                hit_edge = tuple(sorted(min_e[2]))

        # 生成菜单体系
        menu = tk.Menu(self.root, tearoff=0)

        if hit_item:
            menu.add_command(label="✋ 移动目标", command=lambda: self.start_move(hit_type, hit_item))
            menu.add_command(label="❌ 删除目标", command=lambda: self.delete_item(hit_type, hit_item))
        elif hit_axis:
            menu.add_command(label="✋ 移动坐标轴原点", command=self.start_move_origin)
            menu.add_command(label="🔄 旋转坐标轴", command=self.start_rotate_axis)
        elif hit_edge:
            if hit_edge in self.baffles:
                menu.add_command(label="➖ 取消挡板", command=lambda: self.set_baffle(hit_edge, False))
            else:
                menu.add_command(label="🚧 设置挡板 (边墙)", command=lambda: self.set_baffle(hit_edge, True))
        elif 0 <= col < COLS and 0 <= row < ROWS and (col, row) not in self.removed_cells:
            if (col, row) in self.unpassable_cells:
                menu.add_command(label="🟢 取消不可过区域", command=lambda: self.set_unpassable(col, row, False))
            else:
                menu.add_command(label="🔴 设为不可过区域", command=lambda: self.set_unpassable(col, row, True))
                
            if (col, row) in self.split_lines:
                menu.add_command(label="➖ 删除分割线", command=lambda: self.remove_split_line(col, row))
                menu.add_command(label="🔄 旋转分割线", command=lambda: self.rotate_split_line(col, row))
            else:
                menu.add_command(label="✂️ 设置分割线", command=lambda: self.add_split_line(col, row))
        
        if menu.index("end") is not None:
            # 修复 BUG：使用 tk_popup 保证点击其他区域自动关闭菜单
            menu.tk_popup(event.x_root, event.y_root)

    def restore_cell(self, col, row):
        if (col, row) in self.removed_cells:
            self.removed_cells.remove((col, row))
            self.canvas.itemconfig(self.cells[(col, row)], fill="white")

    def start_rotate_axis(self):
        self.mode = "ROTATING_AXIS"
        self.info_label.config(text="【旋转坐标轴】移动鼠标改变方向，左键或右键点击确定", fg="purple")
        
    def start_move_origin(self):
        self.mode = "SET_ORIGIN"
        self.info_label.config(text="【移动原点】请左键点击地图上任意位置作为新原点", fg="red")

    def start_move(self, hit_type, hit_item):
        self.mode = "MOVING"
        self.moving_type = hit_type
        self.moving_item = hit_item
        self.info_label.config(text="【移动模式】移动鼠标调整位置，左键点击确认放下", fg="orange")

    def delete_item(self, hit_type, hit_item):
        # 【修复点】：在删除前确认元素确实还存在，防止连续点击多次删除造成的崩溃
        if hit_type == 'marker':
            if hit_item in self.markers:
                self.canvas.delete(hit_item)
                del self.markers[hit_item]
        elif hit_type == 'waypoint':
            if hit_item in self.waypoints:
                for uid in hit_item['ui_ids']: 
                    self.canvas.delete(uid)
                self.waypoints.remove(hit_item)
                self.update_waypoint_indices()
                self.redraw_path_lines()

    def set_unpassable(self, col, row, state):
        if state and (col, row) not in self.unpassable_cells:
            self.unpassable_cells.add((col, row))
            x, y = col * CELL_SIZE, row * CELL_SIZE 
            z = self.zoom_factor
            lines = []
            for d in range(10, CELL_SIZE * 2, 10):
                if d <= CELL_SIZE:
                    x1, y1 = x + d, y
                    x2, y2 = x, y + d
                else:
                    x1, y1 = x + CELL_SIZE, y + d - CELL_SIZE
                    x2, y2 = x + d - CELL_SIZE, y + CELL_SIZE
                lines.append(self.canvas.create_line(x1*z, y1*z, x2*z, y2*z, fill="#ff6666", width=2, tags="unpassable"))
            self.unpassable_ui[(col, row)] = lines
            self.reorder_layers() 
        elif not state and (col, row) in self.unpassable_cells:
            self.unpassable_cells.remove((col, row))
            for line_id in self.unpassable_ui.pop((col, row), []):
                self.canvas.delete(line_id)

    # --- 挡板绘制与逻辑 ---
    def set_baffle(self, edge, state):
        if state and edge not in self.baffles:
            self.baffles.add(edge)
            z = self.zoom_factor
            x1, y1 = edge[0]
            x2, y2 = edge[1]
            line_id = self.canvas.create_line(x1*z, y1*z, x2*z, y2*z, fill="#0000CD", width=6, tags="baffle")
            self.baffles_ui[edge] = line_id
            self.reorder_layers()
        elif not state and edge in self.baffles:
            self.baffles.remove(edge)
            if edge in self.baffles_ui:
                self.canvas.delete(self.baffles_ui.pop(edge))

    # --- 分割线绘制与逻辑 ---
    def add_split_line(self, col, row, orientation=0):
        if (col, row) in self.split_lines:
            self.remove_split_line(col, row)
        self.split_lines[(col, row)] = orientation
        x, y = col * CELL_SIZE, row * CELL_SIZE
        z = self.zoom_factor
        if orientation == 0: 
            x1, y1 = x, y + CELL_SIZE / 2
            x2, y2 = x + CELL_SIZE, y + CELL_SIZE / 2
        else: 
            x1, y1 = x + CELL_SIZE / 2, y
            x2, y2 = x + CELL_SIZE / 2, y + CELL_SIZE
            
        line_id = self.canvas.create_line(x1*z, y1*z, x2*z, y2*z, fill="gray", width=3, tags="split_line")
        self.split_lines_ui[(col, row)] = line_id
        self.reorder_layers()

    def remove_split_line(self, col, row):
        if (col, row) in self.split_lines:
            del self.split_lines[(col, row)]
            line_id = self.split_lines_ui.pop((col, row), None)
            if line_id:
                self.canvas.delete(line_id)

    def rotate_split_line(self, col, row):
        if (col, row) in self.split_lines:
            orientation = self.split_lines[(col, row)]
            self.add_split_line(col, row, 1 - orientation)

    # --- 配置文件深度保存加载 ---
    def save_map_config(self, auto=False):
        config_path = os.path.join(os.path.dirname(__file__), CONFIG_FILENAME)
        data_to_save = {
            "removed_cells": self.removed_cells, 
            "unpassable_cells": list(self.unpassable_cells),
            "baffles": list(self.baffles), 
            "origin_pos": self.origin_pos,
            "axis_angle": self.axis_angle,
            "split_lines": [{"col": c, "row": r, "orientation": o} for (c, r), o in self.split_lines.items()]
        }
        with open(config_path, 'w') as f: json.dump(data_to_save, f)
        if not auto:
            messagebox.showinfo("成功", f"地图配置已保存至：\n{CONFIG_FILENAME}")

    def load_map_config(self):
        config_path = os.path.join(os.path.dirname(__file__), CONFIG_FILENAME)
        if not os.path.exists(config_path): return messagebox.showwarning("提示", "未找到配置文件")
        try:
            with open(config_path, 'r') as f: loaded_data = json.load(f)
            
            # 清理旧数据
            for (c, r) in self.removed_cells: self.canvas.itemconfig(self.cells[(c, r)], fill="white")
            for (c, r) in list(self.unpassable_cells): self.set_unpassable(c, r, False)
            for b in list(self.baffles): self.set_baffle(b, False)
            for (c, r) in list(self.split_lines.keys()): self.remove_split_line(c, r)
            self.removed_cells.clear()
            
            # 解析配置
            removes = loaded_data.get("removed_cells", []) if isinstance(loaded_data, dict) else (loaded_data if isinstance(loaded_data, list) else [])
            unpassables = loaded_data.get("unpassable_cells", []) if isinstance(loaded_data, dict) else []
            baffles = loaded_data.get("baffles", []) if isinstance(loaded_data, dict) else []
            origin_pos = loaded_data.get("origin_pos", None) if isinstance(loaded_data, dict) else None
            origin_cell = loaded_data.get("origin_cell", None) if isinstance(loaded_data, dict) else None
            angle = loaded_data.get("axis_angle", 0.0) if isinstance(loaded_data, dict) else 0.0
            split_lines = loaded_data.get("split_lines", []) if isinstance(loaded_data, dict) else []

            # 恢复配置
            for col, row in removes:
                if (col, row) in self.cells:
                    self.canvas.itemconfig(self.cells[(col, row)], fill="")
                    self.removed_cells.append((col, row))
            for col, row in unpassables: 
                self.set_unpassable(col, row, True)
            for b in baffles:
                edge = tuple(tuple(p) for p in b)
                self.set_baffle(edge, True)
            for sl in split_lines:
                self.add_split_line(sl["col"], sl["row"], sl["orientation"])
                
            # 自动恢复原点与坐标轴 (兼容旧版基于格子的原点配置)
            if origin_pos:
                self.origin_pos = tuple(origin_pos)
            elif origin_cell:
                self.origin_pos = (origin_cell[0] * CELL_SIZE + CELL_SIZE // 2, origin_cell[1] * CELL_SIZE + CELL_SIZE // 2)

            if self.origin_pos:
                self.axis_angle = angle
                self.mode = "MARKING"
                self.config_frame.pack_forget() 
                self.mark_frame.pack(fill=tk.X, pady=5) 
                self.info_label.config(text="【模式2 - 标点】左键新建，右键呼出菜单(支持操作格子边缘)", fg="green")
                self.render_map_boundaries() 
                self.draw_axes()
                
        except Exception as e: messagebox.showerror("错误", f"加载失败: {e}")

    def finish_map_building(self):
        self.mode = "SET_ORIGIN"
        self.config_frame.pack_forget() 
        self.mark_frame.pack(fill=tk.X, pady=5) 
        self.info_label.config(text="【选择原点】 请在地图上任意点击一个位置作为原点", fg="red")
        self.render_map_boundaries()

    def set_origin(self, ux, uy):
        self.origin_pos = (ux, uy)
        self.mode = "MARKING"
        self.info_label.config(text="【模式2 - 标点】左键新建，右键呼出菜单(支持操作格子边缘)", fg="green")
        self.draw_axes()
        self.redraw_path_lines()

    def add_marker(self, cx, cy, ux, uy):
        item_type = self.current_item_type.get()
        color = "blue" if item_type == "QR" else "magenta"
        r = BASE_MARKER_RADIUS * self.zoom_factor
        m_id = self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline="black", tags="marker")
        self.markers[m_id] = {'type': item_type, 'ux': ux, 'uy': uy}
        self.reorder_layers()

    def update_waypoint_indices(self):
        for i, wp in enumerate(self.waypoints):
            wp['id'] = i
            self.canvas.itemconfig(wp['ui_ids'][1], text=str(i))

    def redraw_path_lines(self):
        self.canvas.delete("path_line") 
        if not self.origin_pos or not self.waypoints: return
        z = self.zoom_factor
        prev_x = self.origin_pos[0] * z
        prev_y = self.origin_pos[1] * z
        for wp in self.waypoints:
            curr_x, curr_y = wp['ux'] * z, wp['uy'] * z
            self.canvas.create_line(prev_x, prev_y, curr_x, curr_y, fill="#8B4513", width=2, dash=(4, 2), tags="path_line")
            prev_x, prev_y = curr_x, curr_y
        self.reorder_layers()

    # --- 旋转坐标数据换算与导出导入 ---
    def euler_to_quat(self, yaw): return [0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0)]
    def quat_to_yaw(self, qx, qy, qz, qw): return math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))

    def import_data(self):
        if not self.origin_pos: return messagebox.showerror("错误", "请先生成地图并选择原点位置！")
        dir_path = filedialog.askdirectory(title="选择包含 markers.json 和 patrol.csv 的文件夹")
        if not dir_path: return
        
        origin_ux = self.origin_pos[0]
        origin_uy = self.origin_pos[1]
        z = self.zoom_factor

        json_path = os.path.join(dir_path, "markers.json")
        if os.path.exists(json_path):
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for item_type in ["QR", "Baby"]:
                    for m in data.get(item_type, []):
                        rot_x = m["real_x_meters"] / METERS_PER_PIXEL
                        rot_y = m["real_y_meters"] / METERS_PER_PIXEL
                        math_x = rot_x * math.cos(self.axis_angle) - rot_y * math.sin(self.axis_angle)
                        math_y = rot_x * math.sin(self.axis_angle) + rot_y * math.cos(self.axis_angle)
                        ux, uy = origin_ux + math_x, origin_uy - math_y
                        
                        cx, cy = ux * z, uy * z
                        color = "blue" if item_type == "QR" else "magenta"
                        r = BASE_MARKER_RADIUS * z
                        m_id = self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline="black", tags="marker")
                        self.markers[m_id] = {'type': item_type, 'ux': ux, 'uy': uy}
                        
        csv_path = os.path.join(dir_path, "patrol.csv")
        if os.path.exists(csv_path):
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    rot_x = float(row['pose_x']) / METERS_PER_PIXEL
                    rot_y = float(row['pose_y']) / METERS_PER_PIXEL
                    math_x = rot_x * math.cos(self.axis_angle) - rot_y * math.sin(self.axis_angle)
                    math_y = rot_x * math.sin(self.axis_angle) + rot_y * math.cos(self.axis_angle)
                    ux, uy = origin_ux + math_x, origin_uy - math_y
                    
                    yaw_real = self.quat_to_yaw(float(row['rot_x']), float(row['rot_y']), float(row['rot_z']), float(row['rot_w']))
                    yaw = yaw_real + self.axis_angle
                    
                    cx, cy = ux * z, uy * z
                    arrow_len = BASE_ARROW_LEN * z
                    ax = cx + arrow_len * math.cos(yaw)
                    ay = cy - arrow_len * math.sin(yaw)
                    
                    shape = (BASE_ARROW_SHAPE[0]*z, BASE_ARROW_SHAPE[1]*z, BASE_ARROW_SHAPE[2]*z)
                    line_id = self.canvas.create_line(cx, cy, ax, ay, arrow=tk.LAST, fill="green", width=BASE_LINE_WIDTH, arrowshape=shape, tags="waypoint")
                    font_wp = ("Arial", max(6, int(12 * z)), "bold")
                    seq_num = len(self.waypoints)
                    text_id = self.canvas.create_text(cx + 15*z, cy + 20*z, text=str(seq_num), fill="darkred", font=font_wp, tags="waypoint")
                    self.waypoints.append({'id': seq_num, 'ux': ux, 'uy': uy, 'yaw': yaw, 'ui_ids': [line_id, text_id]})

        self.redraw_path_lines()
        messagebox.showinfo("导入成功", "已成功基于当前坐标轴姿态，逆向解析并载入标注点位！")

    def export_data(self):
        if not self.origin_pos: return
        dir_path = filedialog.askdirectory(title="选择导出文件夹 (将同时生成 json 和 csv)")
        if not dir_path: return
        
        self.save_map_config(auto=True)
        
        origin_ux = self.origin_pos[0]
        origin_uy = self.origin_pos[1]

        data = {"QR": [], "Baby": []}
        for m_id, marker_info in self.markers.items():
            dx = marker_info['ux'] - origin_ux
            dy = origin_uy - marker_info['uy']
            real_x = (dx * math.cos(self.axis_angle) + dy * math.sin(self.axis_angle)) * METERS_PER_PIXEL
            real_y = (-dx * math.sin(self.axis_angle) + dy * math.cos(self.axis_angle)) * METERS_PER_PIXEL
            data[marker_info['type']].append({"real_x_meters": round(real_x, 3), "real_y_meters": round(real_y, 3)})
            
        json_path = os.path.join(dir_path, "markers.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

        csv_path = os.path.join(dir_path, "patrol.csv")
        headers = ['id', 'pose_x', 'pose_y', 'pose_z', 'rot_x', 'rot_y', 'rot_z', 'rot_w', 'command', '']
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for wp in self.waypoints:
                dx = wp['ux'] - origin_ux
                dy = origin_uy - wp['uy']
                real_x = (dx * math.cos(self.axis_angle) + dy * math.sin(self.axis_angle)) * METERS_PER_PIXEL
                real_y = (-dx * math.sin(self.axis_angle) + dy * math.cos(self.axis_angle)) * METERS_PER_PIXEL
                
                yaw_real = wp['yaw'] - self.axis_angle
                yaw_real = (yaw_real + math.pi) % (2 * math.pi) - math.pi 
                qx, qy, qz, qw = self.euler_to_quat(yaw_real)
                
                writer.writerow([wp['id'], round(real_x, 5), round(real_y, 5), 0.0, round(qx,5), round(qy,5), round(qz,5), round(qw,5), '', ''])

        messagebox.showinfo("导出成功", f"地图配置已静默同步保存！\n\n数据已导出至:\n1. {json_path}\n2. {csv_path}")

if __name__ == "__main__":
    root = tk.Tk()
    app = MapApp(root)
    root.mainloop()
