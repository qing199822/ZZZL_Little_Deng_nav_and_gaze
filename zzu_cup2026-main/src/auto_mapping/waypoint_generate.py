#!/usr/bin/env python3
import matplotlib.pyplot as plt
from matplotlib.widgets import Button
from matplotlib.ticker import MultipleLocator
import math
import csv
import os

class WaypointGenerator:
    def __init__(self):
        # 初始化窗口
        self.fig, self.ax = plt.subplots(figsize=(10, 10))
        self.fig.canvas.manager.set_window_title('ROS2 Waypoint Generator Tool')
        
        # 调整子图布局，给底部的按钮留出空间
        plt.subplots_adjust(bottom=0.15)

        # --- 坐标轴与网格设置 ---
        self.limit = 10
        self.ax.set_xlim(-self.limit, self.limit)
        self.ax.set_ylim(-self.limit, self.limit)
        self.ax.set_aspect('equal')

        # 设置精细刻度：主刻度1m，次刻度0.1m
        self.ax.xaxis.set_major_locator(MultipleLocator(1.0))
        self.ax.xaxis.set_minor_locator(MultipleLocator(0.1))
        self.ax.yaxis.set_major_locator(MultipleLocator(1.0))
        self.ax.yaxis.set_minor_locator(MultipleLocator(0.1))

        # 设置网格线样式
        self.ax.grid(which='major', color='#CCCCCC', linestyle='-', alpha=0.8)
        self.ax.grid(which='minor', color='#EEEEEE', linestyle=':', alpha=0.5)

        # 坐标轴居中显示
        self.ax.spines['left'].set_position('center')
        self.ax.spines['bottom'].set_position('center')
        self.ax.spines['right'].set_color('none')
        self.ax.spines['top'].set_color('none')

        # 数据存储
        self.waypoints = [] # (x, y, yaw)
        self.arrows = []    # 箭头对象
        self.texts = []     # 序号对象
        
        # 交互状态
        self.is_dragging = False
        self.start_x, self.start_y = 0, 0
        self.temp_arrow = None

        # 绑定鼠标事件
        self.fig.canvas.mpl_connect('button_press_event', self.on_press)
        self.fig.canvas.mpl_connect('button_release_event', self.on_release)
        self.fig.canvas.mpl_connect('motion_notify_event', self.on_motion)

        # --- 添加按钮 ---
        # 导出按钮
        ax_export = plt.axes([0.8, 0.05, 0.1, 0.05])
        self.btn_export = Button(ax_export, 'Export', color='lightgreen', hovercolor='green')
        self.btn_export.on_clicked(self.save_to_csv)

        # 撤销按钮
        ax_undo = plt.axes([0.65, 0.05, 0.1, 0.05])
        self.btn_undo = Button(ax_undo, 'Undo', color='orange', hovercolor='red')
        self.btn_undo.on_clicked(lambda x: self.undo())

        # 状态显示文本
        self.status_text = self.fig.text(0.15, 0.06, "Points: 0", fontsize=12, color='blue', fontweight='bold')

    def on_press(self, event):
        if event.inaxes != self.ax: return
        if event.button == 1: # 左键按下
            self.is_dragging = True
            self.start_x, self.start_y = event.xdata, event.ydata
        elif event.button == 3: # 右键撤销
            self.undo()

    def on_motion(self, event):
        if not self.is_dragging or event.inaxes != self.ax: return
        if self.temp_arrow: self.temp_arrow.remove()
        
        # 绘制实时拖拽预览
        self.temp_arrow = self.ax.annotate(
            '', xy=(event.xdata, event.ydata), xytext=(self.start_x, self.start_y),
            arrowprops=dict(arrowstyle="->", color='orange', lw=1, alpha=0.5)
        )
        self.fig.canvas.draw_idle()

    def on_release(self, event):
        if event.button == 1 and self.is_dragging:
            self.is_dragging = False
            if self.temp_arrow:
                self.temp_arrow.remove()
                self.temp_arrow = None

            if event.xdata is None: return
            dx, dy = event.xdata - self.start_x, event.ydata - self.start_y
            
            # 计算偏航角，如果没拖动则默认为0
            yaw = math.atan2(dy, dx) if math.hypot(dx, dy) > 0.1 else 0.0
            
            # 在图上画出确定的箭头
            arr = self.ax.annotate(
                '', 
                xy=(self.start_x + 0.6 * math.cos(yaw), self.start_y + 0.6 * math.sin(yaw)), 
                xytext=(self.start_x, self.start_y),
                arrowprops=dict(arrowstyle="->", color='green', lw=2)
            )
            # 标记序号
            txt = self.ax.text(self.start_x + 0.1, self.start_y + 0.1, str(len(self.waypoints)), 
                               color='darkred', fontsize=10, fontweight='bold')
            
            self.waypoints.append((self.start_x, self.start_y, yaw))
            self.arrows.append(arr)
            self.texts.append(txt)
            self.status_text.set_text(f"Points: {len(self.waypoints)}")
            self.fig.canvas.draw_idle()

    def undo(self):
        if self.waypoints:
            self.waypoints.pop()
            self.arrows.pop().remove()
            self.texts.pop().remove()
            self.status_text.set_text(f"Points: {len(self.waypoints)}")
            self.fig.canvas.draw_idle()

    def euler_to_quat(self, yaw):
        """将 Yaw 转换为四元数 [x, y, z, w]"""
        return [0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0)]

    def save_to_csv(self, event):
        if not self.waypoints:
            print("Error: No waypoints to export!")
            return

        # 获取脚本所在目录，确保保存到当前文件夹
        script_dir = os.path.dirname(os.path.abspath(__file__))
        file_path = os.path.join(script_dir, "patrol.csv")
        
        headers = ['id', 'pose_x', 'pose_y', 'pose_z', 'rot_x', 'rot_y', 'rot_z', 'rot_w', 'command', '']
        
        try:
            with open(file_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                for i, (x, y, yaw) in enumerate(self.waypoints):
                    qx, qy, qz, qw = self.euler_to_quat(yaw)
                    writer.writerow([i, round(x,5), round(y,5), 0.0, 
                                     round(qx,5), round(qy,5), round(qz,5), round(qw,5), '', ''])
            print(f"\nSuccessfully exported {len(self.waypoints)} points to: {file_path}")
            # 保存成功后改变按钮颜色反馈
            self.btn_export.label.set_text("Saved!")
            self.fig.canvas.draw_idle()
        except Exception as e:
            print(f"Failed to save CSV: {e}")

if __name__ == '__main__':
    print("--- Waypoint Generator Instructions ---")
    print("1. Left Click + Drag: Create waypoint and set orientation")
    print("2. Right Click or 'Undo' button: Remove last point")
    print("3. Click 'Export' button: Save points to patrol.csv")
    gen = WaypointGenerator()
    plt.show()
