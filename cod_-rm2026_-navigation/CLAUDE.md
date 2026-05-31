# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

COD (RoboMaster 2026) autonomous navigation system — ROS2 Humble + Nav2 + Livox MID-360 on Ubuntu 22.04.

## Build & Run

```bash
# Build (from repo root)
colcon build --symlink
source install/setup.bash

# Install dependencies (first time)
rosdep install --from-paths src --ignore-src -r -y

# Multi-point waypoint navigation
ros2 launch cod_bringup multiplenav_launch.py

# Single-point navigation
ros2 launch cod_bringup singlenav_launch.py
```

## Architecture

The system relies on a TF tree: `map -> odom -> base_link -> livox_frame`. `small_point_lio` provides LiDAR-inertial odometry (odom->base_link). Static TF publishers bridge the rest — no URDF, by design (KISS principle).

**Perception pipeline:** Livox MID-360 → `livox_ros_driver2` → `pointcloud_to_laserscan` → Nav2 laser scan. `cpp_lidar_filter` strips the robot's own body from the point cloud before it enters the scan converter.

**Navigation pipeline:** Standard Nav2 stack with MPPI controller. `goal_approach_controller` is a Nav2 controller wrapper that clamps linear velocity near goals to prevent overshoot. `pb_nav2_plugins` provides custom behavior tree nodes including a back-up behavior. `pb_omni_pid_pursuit_controller` is a PID-based alternative controller.

**Multi-point navigation:** Waypoints are stored as CSV files in `cod_bringup/wps/`. `waypoint_editor` is an RViz plugin for interactive waypoint editing. The behavior tree (`navigate_through_poses_w_replanning_and_recovery.xml`) drives sequential waypoint visits.

**Mapping:** `slam_toolbox` runs online async SLAM. `auto_save_map.launch.py` auto-saves the map at configurable intervals. Output format is `.pgm` + `.yaml` (no PCD).

**Serial communication:** `ros2_simple_serial` handles UART communication with the robot's MCU (for chassis control), bridged to Nav2 via `fake_vel_transform`.

## Key directories

| Package | Purpose |
|---|---|
| `cod_bringup/` | Launch files, Nav2 params (MPPI, SLAM), behavior trees, CSV waypoints, maps |
| `small_point_lio/` | Point-LIO LiDAR-inertial odometry (forked, modified for MID-360) |
| `livox_ros_driver2/` | Livox MID-360 ROS2 driver (vendored) |
| `pb_nav2_plugins/` | Custom Nav2 behavior tree nodes (back-up action) |
| `pb_omni_pid_pursuit_controller/` | PID-based omnidirectional pursuit controller |
| `goal_approach_controller/` | Nav2 controller wrapper for goal-approach speed limiting |
| `pointcloud_to_laserscan/` | 3D pointcloud → 2D laserscan conversion |
| `cpp_lidar_filter/` | Crop robot body from pointcloud |
| `fake_vel_transform/` | TF and velocity transform bridge between odom/base_link_fake |
| `ros2_simple_serial/` | UART serial communication with MCU |
| `waypoint_editor/` | RViz panel plugin for editing navigation waypoints |

## Sensor setup

- LiDAR: Livox MID-360 (non-repetitive scanning, 360° FOV, topic `/livox/lidar`)
- LiDAR config: `small_point_lio/config/mid360.yaml`
- IMU comes from LiDAR (built-in), topic `/livox/imu`
- Static TF required before launch: `base_link -> livox_frame` (0.1m z offset) and `map -> odom` (identity)

## Related projects in this environment

- `~/deeplearning/ultralytics-8.3.163/` — YOLO training for RM armor plate detection (CNN classification, 12 classes)
- `~/deeplearning/RM_train_data/` — Labeled armor plate image dataset (YOLO format: 1280x720, normalized coordinates)
- `~/code/fifth_test/rm_vision/` — Earlier ROS2 + Gazebo simulation for robot vision/navigation
- `~/Mid_360/Livox-SDK2-master/` — Livox SDK2 (required dependency, already installed)
- `~/code/` — ROS2/CMake/OpenCV learning materials organized by chapter
