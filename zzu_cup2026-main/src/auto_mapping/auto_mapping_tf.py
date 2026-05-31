#!/usr/bin/env python3
import os
import csv
import math
import time
import sys
import threading
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
from tf2_ros import Buffer, TransformListener
from tf2_ros import LookupException, ConnectivityException, ExtrapolationException

class TfWaypointFollower(Node):
    def __init__(self):
        super().__init__('tf_waypoint_follower')
        
        # --- 1. 路径与文件选择逻辑 (直接从同级目录读取，支持传参) ---
        self.script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # 允许通过终端传参: python3 auto_mapping_tf.py patrol2.csv
        if len(sys.argv) > 1:
            filename = sys.argv[1]
        else:
            filename = 'patrol.csv' # 默认文件
        
        self.csv_file = os.path.join(self.script_dir, filename)

        # 检查文件是否存在
        if not os.path.exists(self.csv_file):
            self.get_logger().error(f"❌ 找不到 CSV 文件: {self.csv_file}")
            # 贴心地列出当前目录下所有的 csv 文件供参考
            csv_files = [f for f in os.listdir(self.script_dir) if f.endswith('.csv')]
            self.get_logger().info(f"💡 当前目录下的可用 CSV 有: {csv_files}")
            sys.exit(1)
        else:
            self.get_logger().info(f"✅ 已锁定 CSV 文件: {self.csv_file}")

        # --- 2. 核心容差参数 (RM 哨兵实战建议值) ---
        self.xy_tolerance = 0.30          # 到达目标的容差(米)
        self.timeout_per_point = 60.0     # 每个点最多给 60 秒，到了就强制切下一个
        self.stuck_check_interval = 5.0   # 每 5 秒检查一次是否卡死
        self.stuck_move_tolerance = 0.12  # 如果 5 秒内移动距离小于 12cm，判定为卡死

        # --- 3. 初始化 ROS 组件 ---
        # 像 RViz2 一样，直接发布给 Nav2 的目标接收话题
        self.goal_pub = self.create_publisher(PoseStamped, '/goal_pose', 10)
        
        # 初始化 TF 监听器，用于查询机器人实时位置
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        # 开启一个后台线程专门跑逻辑，不阻塞 ROS 的 spin
        self.logic_thread = threading.Thread(target=self.run_logic)
        self.logic_thread.start()

    def get_current_pose(self):
        """查询 TF 树，获取当前机器人在 map 坐标系下的位置"""
        try:
            # 查询从 map 到 base_link 的最新变换
            t = self.tf_buffer.lookup_transform(
                'map', 
                'base_link', 
                rclpy.time.Time())
            return t.transform.translation.x, t.transform.translation.y
        except (LookupException, ConnectivityException, ExtrapolationException) as e:
            # 建图初期 TF 可能会断，这里做个容错
            return None, None

    def calculate_distance(self, x1, y1, x2, y2):
        """计算两点之间的欧式距离"""
        return math.hypot(x2 - x1, y2 - y1)

    def run_logic(self):
        """后台逻辑线程：发点 -> 监控 TF -> 判定 -> 下一个点"""
        
        # --- A. 自动化就绪检查 ---
        self.get_logger().info("⏳ 正在等待系统就绪 (等待 TF 和 Nav2 接收器)...")
        
        # 检查点 1: 等待 TF 树通畅
        while rclpy.ok():
            curr_x, curr_y = self.get_current_pose()
            if curr_x is not None:
                break
            time.sleep(0.5)

        # 检查点 2: 等待 Nav2 订阅 /goal_pose (防止第一个点发出去瞬间丢包)
        while rclpy.ok():
            if self.goal_pub.get_subscription_count() > 0:
                break
            time.sleep(0.5)

        self.get_logger().info("🚀 系统完全就绪，开始执行仿 RViz 自动发点逻辑！")

        # --- B. 解析 CSV ---
        poses = []
        try:
            with open(self.csv_file, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    poses.append(row)
        except Exception as e:
            self.get_logger().error(f"解析 CSV 失败: {e}")
            return

        total_points = len(poses)
        
        # --- C. 遍历执行每一个点 ---
        for i, row in enumerate(poses):
            target_x = float(row['pose_x'])
            target_y = float(row['pose_y'])
            
            # 构造 PoseStamped 消息
            goal_msg = PoseStamped()
            goal_msg.header.frame_id = 'map'
            goal_msg.header.stamp = self.get_clock().now().to_msg()
            goal_msg.pose.position.x = target_x
            goal_msg.pose.position.y = target_y
            goal_msg.pose.position.z = float(row['pose_z'])
            goal_msg.pose.orientation.x = float(row['rot_x'])
            goal_msg.pose.orientation.y = float(row['rot_y'])
            goal_msg.pose.orientation.z = float(row['rot_z'])
            goal_msg.pose.orientation.w = float(row['rot_w'])

            # 发送目标！
            self.get_logger().info(f"\n=====================================")
            self.get_logger().info(f"➡️ 正在前往第 {i+1}/{total_points} 个点: ({target_x:.2f}, {target_y:.2f})")
            self.goal_pub.publish(goal_msg)

            # --- D. 进入单点监控循环 ---
            start_time = time.time()
            last_check_time = time.time()
            
            # 用于卡死检测的参考点
            last_check_x, last_check_y = self.get_current_pose() 

            while rclpy.ok():
                time.sleep(0.2) # 控制查询频率 5Hz，不占满 CPU

                curr_x, curr_y = self.get_current_pose()
                if curr_x is None:
                    continue

                # 计算当前距离目标的距离
                dist_to_goal = self.calculate_distance(curr_x, curr_y, target_x, target_y)

                # 【判定 1：是否到达？ (直接截断防止震荡)】
                if dist_to_goal < self.xy_tolerance:
                    self.get_logger().info(f"✅ 成功到达第 {i+1} 个点！误差 {dist_to_goal:.2f}m，小于容差。")
                    break

                now = time.time()
                elapsed_time = now - start_time

                # 【判定 2：是否整体超时？】
                if elapsed_time > self.timeout_per_point:
                    self.get_logger().warn(f"⚠️ 第 {i+1} 个点执行超时 ({self.timeout_per_point}s)！强行切下一个点。")
                    break

                # 【判定 3：是否卡死/原地打转？】
                if now - last_check_time > self.stuck_check_interval:
                    dist_moved = self.calculate_distance(curr_x, curr_y, last_check_x, last_check_y)
                    
                    if dist_moved < self.stuck_move_tolerance:
                        self.get_logger().error(f"❌ 侦测到车辆卡死！{self.stuck_check_interval}秒内仅移动了 {dist_moved:.2f}m。放弃当前点！")
                        break
                    
                    # 更新卡死检测参考点
                    last_check_time = now
                    last_check_x = curr_x
                    last_check_y = curr_y

                # 打印进度 (每隔 2 秒打印一次，免得刷屏)
                if int(now * 10) % 20 == 0: 
                    self.get_logger().info(f"   距目标: {dist_to_goal:.2f}m | 已用时: {elapsed_time:.1f}s")

        self.get_logger().info("\n🎉 所有任务点执行完毕！")
        
        # 执行完毕后结束节点
        # rclpy.shutdown()  # 如果你想让脚本跑完自动退出终端，可以解除此行注释


def main(args=None):
    rclpy.init(args=args)
    node = TfWaypointFollower()
    
    # 因为我们在 node 内部开启了子线程跑逻辑，这里直接 spin 维护 TF 监听即可
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        # 确保 rclpy 正常关闭
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()
