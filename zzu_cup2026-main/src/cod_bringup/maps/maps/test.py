import os
import yaml
import matplotlib.pyplot as plt
from PIL import Image
import glob

def draw_world_axes():
    # 1. 自动寻找同级目录下的 pgm 和 yaml 文件
    pgm_files = glob.glob("*.pgm")
    yaml_files = glob.glob("*.yaml")

    if not pgm_files or not yaml_files:
        print("错误: 未能在当前目录下找到 .pgm 或 .yaml 文件")
        return

    # 默认取第一个找到的文件对（假设文件名相同）
    pgm_path = pgm_files[0]
    yaml_path = yaml_files[0]
    
    print(f"正在读取图片: {pgm_path}")
    print(f"正在读取配置: {yaml_path}")

    # 2. 读取 YAML 配置文件
    with open(yaml_path, 'r') as f:
        map_metadata = yaml.safe_load(f)

    resolution = map_metadata['resolution']  # 米/像素
    # origin 是地图左下角像素在世界坐标系下的 [x, y, yaw]
    origin_x, origin_y, _ = map_metadata['origin']

    # 3. 加载图片
    img = Image.open(pgm_path)
    img_w, img_h = img.size

    # 4. 计算世界坐标系原点 (0, 0) 在图像像素坐标系下的位置
    # ROS 坐标系定义：origin 是图像左下角在世界系的位置
    # 像素 (px, py) 计算公式：
    # px = (world_x - origin_x) / resolution
    # py_from_bottom = (world_y - origin_y) / resolution
    # 由于图像坐标系 y 轴向下，所以 py = height - py_from_bottom
    
    world_origin_px = (0.0 - origin_x) / resolution
    world_origin_py = img_h - ((0.0 - origin_y) / resolution)

    # 5. 定义轴的长度（单位：米），例如画一个 1 米长的轴
    axis_length_m = 1.0 
    axis_length_px = axis_length_m / resolution

    # 6. 使用 Matplotlib 绘图
    fig, ax = plt.subplots(figsize=(10, 10))
    ax.imshow(img, cmap='gray')

    # 绘制原点
    ax.plot(world_origin_px, world_origin_py, 'yo', markersize=8, label='World Origin (0,0)')

    # 绘制 X 轴 (红色)
    # 在图像坐标系中，X正方向通常向右
    ax.arrow(world_origin_px, world_origin_py, axis_length_px, 0, 
             head_width=axis_length_px*0.1, head_length=axis_length_px*0.15, 
             fc='red', ec='red', label='X Axis (1m)')

    # 绘制 Y 轴 (绿色)
    # 在世界坐标系中 Y 向上，在图像坐标系中向上代表 y 减小
    ax.arrow(world_origin_px, world_origin_py, 0, -axis_length_px, 
             head_width=axis_length_px*0.1, head_length=axis_length_px*0.15, 
             fc='green', ec='green', label='Y Axis (1m)')

    # 辅助标注
    plt.text(world_origin_px + 5, world_origin_py - 5, "(0,0)", color='yellow', fontweight='bold')
    plt.title(f"Map: {pgm_path}\nResolution: {resolution}m/px")
    plt.legend()
    
    print(f"坐标原点像素位置: ({world_origin_px:.2f}, {world_origin_py:.2f})")
    plt.show()

if __name__ == "__main__":
    draw_world_axes()
