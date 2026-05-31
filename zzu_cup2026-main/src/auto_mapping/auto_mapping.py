#!/usr/bin/env python3
import os
import csv
import sys
import rclpy
from geometry_msgs.msg import PoseStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult

def main():
    # 初始化 ROS 2
    rclpy.init()
    
    # 实例化 Nav2 简单指挥官
    navigator = BasicNavigator()

    # ==========================================
    # 1. 灵活的文件读取逻辑
    # ==========================================
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    # 允许终端传参，例如: python3 auto_mapping.py go_home.csv
    filename = sys.argv[1] if len(sys.argv) > 1 else 'patrol.csv'
    csv_file = os.path.join(script_dir, filename)

    if not os.path.exists(csv_file):
        navigator.get_logger().error(f"❌ 找不到指定的 CSV 文件: {csv_file}")
        sys.exit(1)

    navigator.get_logger().info(f"✅ 成功锁定航点文件: {filename}")

    # ==========================================
    # 2. 安全的系统就绪检查
    # ==========================================
    navigator.get_logger().info("⏳ 正在等待 Nav2 导航栈就绪 (等待 bt_navigator 和 waypoint_follower)...")
    
    # 【核心细节】：因为你是 SLAM 建图，没有 AMCL 定位节点。
    # 必须把 localizer 指向 'bt_navigator'，否则它会傻等 AMCL 导致永远卡死！
    navigator.waitUntilNav2Active(localizer='bt_navigator')
    
    navigator.get_logger().info("🚀 Nav2 导航栈完全就绪！")

    # ==========================================
    # 3. 解析 CSV 航点
    # ==========================================
    poses = []
    try:
        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                p = PoseStamped()
                p.header.frame_id = 'map'
                p.pose.position.x = float(row['pose_x'])
                p.pose.position.y = float(row['pose_y'])
                p.pose.position.z = float(row['pose_z'])
                p.pose.orientation.x = float(row['rot_x'])
                p.pose.orientation.y = float(row['rot_y'])
                p.pose.orientation.z = float(row['rot_z'])
                p.pose.orientation.w = float(row['rot_w'])
                poses.append(p)
    except Exception as e:
        navigator.get_logger().error(f"❌ 解析 CSV 文件失败，请检查文件格式: {e}")
        sys.exit(1)

    if not poses:
        navigator.get_logger().error("❌ CSV 文件为空，没有可执行的航点！")
        sys.exit(1)

    # 发送前刷新时间戳
    for p in poses:
        p.header.stamp = navigator.get_clock().now().to_msg()

    # ==========================================
    # 4. 执行航点跟随 (Follow Waypoints)
    # ==========================================
    total_points = len(poses)
    navigator.get_logger().info(f"📍 开始执行【航点跟随】任务，共计 {total_points} 个目标点...")
    
    # 调用专门处理多点的 API
    navigator.followWaypoints(poses)

    # ==========================================
    # 5. 实时监控与反馈
    # ==========================================
    try:
        while not navigator.isTaskComplete():
            feedback = navigator.getFeedback()
            if feedback:
                # current_waypoint 是从 0 开始的索引
                curr_index = feedback.current_waypoint
                navigator.get_logger().info(
                    f"➡️ 正在前往第 {curr_index + 1}/{total_points} 个目标点...", 
                    throttle_duration_sec=3.0 # 每3秒打印一次，防刷屏
                )
    except KeyboardInterrupt:
        # 【安全保障】：如果你按 Ctrl+C，立刻向底层发送取消指令，让车刹停
        navigator.get_logger().warn("🛑 接收到手动中断信号，正在刹停机器人...")
        navigator.cancelTask()
        rclpy.shutdown()
        sys.exit(0)

    # ==========================================
    # 6. 任务结果判定
    # ==========================================
    result = navigator.getResult()
    if result == TaskResult.SUCCEEDED:
        navigator.get_logger().info("🎉 所有航点均已成功到达！跑图任务圆满结束。")
    elif result == TaskResult.CANCELED:
        navigator.get_logger().warn("⚠️ 任务被手动取消。")
    elif result == TaskResult.FAILED:
        # FollowWaypoints 只有在极度严重的情况下（比如底层服务器崩溃）才会返回 FAILED
        # 如果只是某个点去不到，它会跳过并最终返回 SUCCEEDED（并在日志中提示遗漏了哪些点）
        navigator.get_logger().error("❌ 任务执行失败！")

    # 结束进程
    rclpy.shutdown()

if __name__ == '__main__':
    main()
