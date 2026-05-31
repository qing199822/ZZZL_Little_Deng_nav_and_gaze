# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

ROS 2 Humble workspace for RoboMaster autonomous navigation, containing three independent projects:

- **cod_-rm2026_-navigation** — COD team RM2026 navigation stack. Nav2 + MPPI controller + Livox MID-360. Provides single-point and multi-point waypoint navigation.
- **pb2025_sentry_nav-main** — SMBU PolarBear 2025 sentry navigation. Full stack with point_lio (LiDAR-inertial odometry), small_gicp relocalization, terrain analysis, namespace support, and simulation/gazebo launch integration.
- **rmu_gazebo_simulator-main** — Gazebo Ignition Fortress simulation environment with rmul/rmuc 2024/2025 worlds, web-based remote control, and robot chassis/gimbal/shoot control.

## Build & Run

```bash
# Build entire workspace (from workspace root)
colcon build --symlink-install
source install/setup.bash

# Release build
colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Release

# Install dependencies
rosdep install -r --from-paths src --ignore-src --rosdistro $ROS_DISTRO -y

# --- COD navigation ---
# Single-point navigation (after launching LiDAR driver)
ros2 launch cod_bringup singlenav_launch.py
# Multi-point navigation
ros2 launch cod_bringup multiplenav_launch.py

# --- PolarBear sentry navigation (simulation) ---
ros2 launch pb2025_nav_bringup rm_navigation_simulation_launch.py world:=rmuc_2025 slam:=False

# --- PolarBear sentry navigation (real robot) ---
ros2 launch pb2025_nav_bringup rm_navigation_reality_launch.py world:=<MAP_NAME> slam:=False

# --- Gazebo simulator ---
ros2 launch rmu_gazebo_simulator bringup_sim.launch.py
```

## Architecture

### Directory layout

```
├── cod_-rm2026_-navigation/      # COD team navigation (standalone)
│   └── src/
│       ├── cod_bringup/           # Launch files, Nav2 params, maps, CSV waypoints
│       ├── cpp_lidar_filter/      # Crop robot body from pointcloud
│       ├── fake_vel_transform/    # TF & velocity transform bridge
│       ├── goal_approach_controller/  # Nav2 controller wrapper: limit speed near goal
│       ├── livox_ros_driver2/     # Livox MID-360 driver (vendored)
│       ├── pb_nav2_plugins/       # Custom Nav2 BT nodes (backup behavior)
│       ├── pb_omni_pid_pursuit_controller/  # PID omnidirectional controller
│       ├── pointcloud_to_laserscan/  # 3D pointcloud → 2D laserscan
│       ├── ros2_simple_serial/    # UART serial with MCU
│       ├── small_point_lio/       # Point-LIO odometry (forked for MID-360)
│       └── waypoint_editor/       # RViz panel plugin for waypoint editing
│
├── pb2025_sentry_nav-main/       # PolarBear sentry navigation (standalone)
│   ├── pb2025_nav_bringup/        # Launch files, config, maps, PCD priors
│   ├── loam_interface/            # point_lio odometry interface (cloud re-registration)
│   ├── sensor_scan_generation/    # Pointcloud coordinate transforms
│   ├── terrain_analysis/          # Near-field (≤4m) terrain analysis → intensity
│   ├── terrain_analysis_ext/      # Far-field (>4m) terrain analysis → intensity
│   ├── pointcloud_to_laserscan/   # terrain_map → LaserScan
│   ├── point_lio/                 # LiDAR-inertial odometry (submodule)
│   ├── small_gicp_relocalization/ # Relocalization (submodule)
│   ├── pb_omni_pid_pursuit_controller/  # PID omnidirectional controller
│   ├── pb_nav2_plugins/           # Custom Nav2 BT nodes
│   ├── pb_teleop_twist_joy/       # PS4 joystick control
│   ├── ign_sim_pointcloud_tool/   # Add `time` field for Gazebo pointclouds
│   ├── fake_vel_transform/        # Virtual velocity reference TF for gimbal spin
│   └── livox_ros_driver2/         # Livox driver (submodule)
│
└── rmu_gazebo_simulator-main/    # Gazebo Ignition Fortress simulator
    └── rmu_gazebo_simulator/
        ├── config/                # Vehicle config, gz_world.yaml
        ├── launch/                # bringup_sim.launch.py
        ├── models/                # Robot models, objects
        ├── worlds/                # rmuc/rmul 2024/2025 worlds
        └── scripts/              # Web control (player/referee)
```

### Key design decisions

- **TF tree** — Both nav stacks manually publish static TF transforms rather than using URDF/robot_state_publisher (KISS principle). Essential transforms: `map -> odom -> base_link -> livox_frame`, plus `lidar_odom -> odom` for the point_lio pipeline.
- **Namespace** — PolarBear uses a ROS namespace (`red_standard_robot1` by default) for multi-robot extensibility; COD does not.
- **Slam vs Navigation** — Both projects support SLAM mode (slam_toolbox or point_lio mapping) and navigation-only mode (with pre-built map + relocalization).
- **Simulation** — Gazebo pointclouds need a `time` field added (`ign_sim_pointcloud_tool`) for point_lio compatibility; the simulator runs on Ignition Fortress.
- **Terrain analysis** — PolarBear uses a two-stage terrain analysis pipeline: near-map (≤4m) and far-map (>4m), encoding obstacle height into PointCloud intensity for the controller.

### Launch argument conventions

PolarBear launch files accept `namespace`, `world`, `slam`, `map`, `prior_pcd_file`, `params_file`, `use_sim_time`, `use_composition`, `use_rviz`, `autostart`, `use_robot_state_pub`. COD launch files use separate files for single/multi-point navigation and inline config.
