include "map_builder.lua"
include "trajectory_builder.lua"

options = {
  map_builder = MAP_BUILDER,
  trajectory_builder = TRAJECTORY_BUILDER,
  map_frame = "map",
  tracking_frame = "base_link",       -- 【修改1】COD使用的是 base_link，而不是 base_footprint
  published_frame = "odom",           -- Cartographer负责发布 map -> odom 的TF
  odom_frame = "odom",
  provide_odom_frame = false,         -- 【关键】由 Point-LIO 提供高精度 odom -> base_link
  publish_frame_projected_to_2d = true,
  use_odometry = true,                -- 使用 Point-LIO 的里程计
  use_nav_sat = false,
  use_landmarks = false,
  num_laser_scans = 1,                -- 接收转换后的 2D scan
  num_multi_echo_laser_scans = 0,
  num_subdivisions_per_laser_scan = 1,
  num_point_clouds = 0,
  lookup_transform_timeout_sec = 0.2,
  submap_publish_period_sec = 0.3,
  pose_publish_period_sec = 5e-3,
  trajectory_publish_period_sec = 30e-3,
  rangefinder_sampling_ratio = 1.,
  odometry_sampling_ratio = 1.0,
  fixed_frame_pose_sampling_ratio = 1.,
  imu_sampling_ratio = 1.,
  landmarks_sampling_ratio = 1.,
}

MAP_BUILDER.use_trajectory_builder_2d = true

-- 扫描匹配参数调整
TRAJECTORY_BUILDER_2D.min_range = 0.30  -- 避开机器人自身遮挡
TRAJECTORY_BUILDER_2D.max_range = 10.0  -- 场地通常不需要特别大，15米足够
TRAJECTORY_BUILDER_2D.missing_data_ray_length = 5.
TRAJECTORY_BUILDER_2D.use_imu_data = false -- 【关键】由Point-LIO处理IMU，这里Carto只做2D闭环
TRAJECTORY_BUILDER_2D.use_online_correlative_scan_matching = true 
TRAJECTORY_BUILDER_2D.motion_filter.max_angle_radians = math.rad(0.1)

POSE_GRAPH.constraint_builder.min_score = 0.65
POSE_GRAPH.constraint_builder.global_localization_min_score = 0.7

return options
