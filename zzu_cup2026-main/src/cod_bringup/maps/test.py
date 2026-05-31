import cv2
import yaml
import numpy as np
import os
import glob

def draw_world_axes(image_path, yaml_path):
    # 1. 加载 YAML 元数据
    with open(yaml_path, 'r') as f:
        meta = yaml.safe_load(f)
    
    resolution = meta['resolution']    # 每一个像素代表多少米
    origin = meta['origin']            # 地图左下角在世界坐标系中的位置 [x, y, yaw]
    origin_x, origin_y = origin[0], origin[1]
    
    # 2. 加载图片
    img = cv2.imread(image_path)
    if img is None:
        print(f"无法读取图片: {image_path}")
        return
    
    h, w = img.shape[:2]
    print(f"地图尺寸: {w}x{h}, 分辨率: {resolution} m/pix")

    # 3. 坐标转换函数 (世界坐标 -> 像素坐标)
    # ROS 地图坐标系：原点在左下角，Y轴向上
    # OpenCV 图像坐标系：原点在左上角，Y轴向下
    def world_to_pixel(wx, wy):
        px = int((wx - origin_x) / resolution)
        py = int(h - (wy - origin_y) / resolution)
        return (px, py)

    # 4. 计算关键点
    # 世界坐标系原点 (0, 0)
    origin_px = world_to_pixel(0, 0)
    
    # X 轴终点 (比如画 1 米长)
    axis_length = 1.0 # 单位：米
    x_axis_px = world_to_pixel(axis_length, 0)
    
    # Y 轴终点
    y_axis_px = world_to_pixel(0, axis_length)

    # 5. 绘图
    # 绘制 X 轴 (红色)
    cv2.arrowedLine(img, origin_px, x_axis_px, (0, 0, 255), 2, tipLength=0.3)
    cv2.putText(img, "X", x_axis_px, cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
    
    # 绘制 Y 轴 (绿色)
    cv2.arrowedLine(img, origin_px, y_axis_px, (0, 255, 0), 2, tipLength=0.3)
    cv2.putText(img, "Y", y_axis_px, cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

    # 标出原点
    cv2.circle(img, origin_px, 3, (255, 0, 0), -1)
    cv2.putText(img, "(0,0)", (origin_px[0]+5, origin_px[1]-5), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 0, 0), 1)

    # 6. 显示与保存
    cv2.imshow("World Axes", img)
    output_name = "map_with_axes.png"
    cv2.imwrite(output_name, img)
    print(f"结果已保存至: {output_name}")
    cv2.waitKey(0)
    cv2.destroyAllWindows()

if __name__ == "__main__":
    # 自动搜索当前目录下的 yaml 文件
    yaml_files = glob.glob("*.yaml")
    
    if not yaml_files:
        print("当前文件夹下未找到 .yaml 文件")
    else:
        for y_file in yaml_files:
            # 假设 pgm 文件名与 yaml 配置中的 image 字段一致或与 yaml 同名
            with open(y_file, 'r') as f:
                data = yaml.safe_load(f)
                image_name = data.get('image', y_file.replace('.yaml', '.pgm'))
            
            if os.path.exists(image_name):
                print(f"处理: {image_name} 使用配置 {y_file}")
                draw_world_axes(image_name, y_file)
            else:
                print(f"找不到对应的图片文件: {image_name}")