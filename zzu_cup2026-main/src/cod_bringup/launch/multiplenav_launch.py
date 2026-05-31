import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, GroupAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from launch_ros.substitutions import FindPackageShare
from launch_ros.actions import SetRemap
from launch.actions import ExecuteProcess # 确保顶部导入了这一行

def generate_launch_description():
    # 获取包的共享目录
    bring_up_dir = get_package_share_directory('cod_bringup')

    rviz_config_file = os.path.join(bring_up_dir, 'rviz', 'cod_nav.rviz')
    # explore_lite 的参数文件路径
    explore_params_file = os.path.join(bring_up_dir, 'params', 'explore_lite.yaml')

    # 声明启动参数
    declare_use_sim_time = DeclareLaunchArgument(
        'use_sim_time', default_value='false',
        description='Use simulation (Gazebo) clock if true')
    declare_slam_params_file = DeclareLaunchArgument(
        'slam_params_file', default_value=os.path.join(bring_up_dir,'params','mapper_params_online_async.yaml')
    )
    declare_nav2_params_file = DeclareLaunchArgument(
        'nav2_params_file',default_value=os.path.join(bring_up_dir,'params','singlenav2_params.yaml')
    )
    # 【新增】探索节点开关参数
    declare_use_explore = DeclareLaunchArgument(
        'use_explore', default_value='false',
        description='Whether to start explore_lite for autonomous exploration'
    )

    use_sim_time = LaunchConfiguration('use_sim_time')
    slam_params_file = LaunchConfiguration('slam_params_file')
    nav2_params_file = LaunchConfiguration('nav2_params_file')
    use_explore = LaunchConfiguration('use_explore')

    # 定义节点和包含的launch文件
    load_nodes = GroupAction(
        actions=[
            # 1. 启动 Livox 驱动
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    os.path.join(get_package_share_directory('livox_ros_driver2'), 'launch', 'msg_MID360_launch.py')
                )
            ),
            
            # (可选) COD原有的过滤车身节点，保留以兼容原先可能有其他功能吃这个话题
            Node(
                package='cpp_lidar_filter',
                executable='lidar_filter_node',
                name='my_lidar_filter',
                output='screen',
                parameters=[{
                    'input_topic': '/livox/lidar/pointcloud',  
                    'output_topic': '/livox/lidar_filtered',
                    'min_x': -0.2, 'max_x': 0.2,
                    'min_y': -0.2, 'max_y': 0.4,
                    'min_z': -0.1, 'max_z': 0.2,
                    'negative': True,   
                    'leaf_size': 0.05   
                }]
            ),
            
            Node(
                package='patchworkpp',
                executable='patchworkpp_node',
                name='patchworkpp_node',
                output='screen',
                remappings=[
                    ("pointcloud_topic", "/livox/lidar_filtered"), 
                ],
                parameters=[{
                    "base_frame": "base_link",
                    "use_sim_time": use_sim_time,
                    
                    # ==========================================
                    # 1. 传感器与范围参数
                    # ==========================================
                    "sensor_height": 0.35,      # 【关键】必须与实车雷达中心到地面的垂直距离完全一致！
                    "min_range": 0.35,           # 不处理车身内部的点（虽然你前面 filter 过了，这里双保险）
                    "max_range": 15.0,          # 算法最远处理距离。RM场地不需要看太远，15米省算力且足够导航
                    
                    # ==========================================
                    # 2. 地面厚度与平面拟合参数 (控制避障的灵敏度)
                    # ==========================================
                    "th_seeds": 0.25,           # 初始地面种子点的容差。场地较平，设为 0.15m
                    "th_dist": 0.25,            # 点到拟合平面的距离小于此值即视为地面！
                                                # 【注】如果这里太大(比如0.3)，算法会把别的机器人的脚盘/矮障碍物当成地面导致撞车。0.15对MID360很合适。
                    
                    # ==========================================
                    # 3. 斜坡容忍度参数 (关系到能不能正常上高地)
                    # ==========================================
                    "uprightness_thr": 0.7,    # 地面法向量的Z分量。
                                                # 【计算公式】cos(最大坡度)。
                                                # 0.85 对应的最大坡度是 31°。RM场地斜坡一般在 20° 左右，所以 0.85 既能完美上坡，又能把墙壁（0°）当成障碍物。
                    
                    # ==========================================
                    # 4. 垂直面过滤参数 (防误判墙根)
                    # ==========================================
                    "th_seeds_v": 0.25,         # 识别垂直结构（如墙壁、柱子）的阈值
                    "th_dist_v": 0.1,           # 垂直结构的厚度阈值。这能防止把连着地面的墙根误判为地面
                    
                    # ==========================================
                    # 5. 点云数量与迭代参数 (适配 MID360)
                    # ==========================================
                    "num_iter": 3,              # 平面拟合迭代次数，3次性能与精度平衡得最好
                    "num_lpr": 20,              # 用于估计初始地面的最低点数量。MID360单帧点密，给20抗噪能力更强
                    "num_min_pts": 15,          # 每个网格内最少点数。少于此值算法就不拟合地面了，防止空间飞点噪点被判为地面
                    
                    "verbose": False            # 调试时可开 True 看耗时，比赛或实车运行务必设为 False 节省CPU
                }]
            ),

            # 2. 启动 Point-LIO
            Node(
                package="point_lio",
                executable="pointlio_mapping",
                name="point_lio",
                output="screen",
                parameters=[
                    PathJoinSubstitution([FindPackageShare("point_lio"), "config", "mid360.yaml"])
                ],
            ),

            # 3. Loam Interface: 统一坐标系与对齐时间戳
            # 订阅: /Odometry, /cloud_registered (Point-LIO默认输出)
            # 发布: /lidar_odometry, /registered_scan
            Node(
                package="loam_interface",
                executable="loam_interface_node",
                name="loam_interface",
                output="screen",
                parameters=[{
                    "state_estimation_topic": "/aft_mapped_to_init", 
                    "registered_scan_topic": "/cloud_registered", 
                    "odom_frame": "odom",
                    "base_frame": "base_link",       
                    "lidar_frame": "livox_frame",    
                }],
            ),

            # # 4. 局部地形分析 (可选，给Nav2 Local Costmap使用)
            # # 自动订阅 /lidar_odometry 和 /registered_scan
            # Node(
            #     package='terrain_analysis',
            #     executable='terrainAnalysis',
            #     name='terrain_analysis',
            #     output='screen',
            #     parameters=[{
            #         "scanVoxelSize": 0.05,
            #         "decayTime": 2.0,
            #         "noDecayDis": 4.0,
            #         "clearingDis": 8.0,
            #         "useSorting": True,
            #         "quantileZ": 0.1,
            #         "vehicleHeight": 0.2,
            #         "minRelZ": -1.5,
            #         "maxRelZ": 0.8,
            #         "disRatioZ": 0.2,
            #     }],
            # ),

            # # 5. 大范围地形分析 (提取纯净障碍物，供建图使用)
            # # 自动订阅 /lidar_odometry 和 /registered_scan
            # Node(
            #     package="terrain_analysis_ext",
            #     executable="terrainAnalysisExt",
            #     name="terrain_analysis_ext",
            #     output="screen",
            #     parameters=[{
            #         "scanVoxelSize": 0.1,
            #         "decayTime": 2.0,
            #         "clearingDis": 20.0,
            #         "useSorting": True,
            #         "quantileZ": 0.2,
            #         "vehicleHeight": 1.0,
            #         "lowerBoundZ": -1.5,
            #         "upperBoundZ": 0.4,
            #         "disRatioZ": 0.2,
            #         "checkTerrainConn": False,
            #         "terrainUnderVehicle": -0.75,
            #     }],
            # ),

            # 6. 将处理后的大范围纯净点云转为2D激光数据
            Node(
                package='pointcloud_to_laserscan', 
                executable='pointcloud_to_laserscan_node',
                # 关键：改用 /livox/lidar_filtered 确保有足够多的障碍物点
                remappings=[('cloud_in',  '/livox/lidar_filtered'), 
                            ('scan', '/obstacle_scan')],        
                parameters=[{
                    'target_frame': 'base_link',
                    'transform_tolerance': 0.05,
                    'min_height': 0.3,  # 稍微包含一点低处，但不包含地面
                    'max_height': 0.9,
                    'angle_min': -3.1415926,
                    'angle_max': 3.1415926,
                    'angle_increment': 0.0087,
                    'scan_time': 0.1,               
                    'range_min': 0.3,
                    'range_max': 25.0, # 室内/场地 15米足够
                    'use_inf': True
                }],
                name='pointcloud_to_laserscan_slam'
            ),

            # 6. 将处理后的大范围纯净点云转为2D激光数据
            Node(
                package='pointcloud_to_laserscan', 
                executable='pointcloud_to_laserscan_node',
                # 关键：改用 /livox/lidar_filtered 确保有足够多的障碍物点
                # remappings=[('cloud_in',  '/terrain_map'), 
                #             ('scan', '/scan_nav')], 
                remappings=[('cloud_in',  '/livox/lidar_filtered'), 
                            ('scan', '/scan_nav')],         
                parameters=[{
                    'target_frame': 'base_link',
                    'transform_tolerance': 0.05,
                    'min_height': 0.3,  # 稍微包含一点低处，但不包含地面
                    'max_height': 0.9,
                    'angle_min': -3.1415926,
                    'angle_max': 3.1415926,
                    'angle_increment': 0.0087,
                    'scan_time': 0.1,               
                    'range_min': 0.3,
                    'range_max': 10.0, # 室内/场地 15米足够
                    'use_inf': True
                }],
                name='pointcloud_to_laserscan_nav'
            ),

            # 7. SLAM Toolbox 节点 (此处使用的是 cartographer)
            Node(
                package='cartographer_ros',
                executable='cartographer_node',
                name='cartographer_node',
                output='screen',
                parameters=[{'use_sim_time': use_sim_time}],
                arguments=['-configuration_directory', os.path.join(bring_up_dir, 'params'),
                           '-configuration_basename', 'cod_cartographer_2d.lua'],
                remappings=[
                    ('scan', '/obstacle_scan'), # 对应第6步 pointcloud_to_laserscan 发布的2D雷达话题
                    ('odom', '/lidar_odometry')    # 对应 point_lio 发布的里程计话题
                ]
            ),
            Node(
                package='cartographer_ros',
                executable='cartographer_occupancy_grid_node',
                name='cartographer_occupancy_grid_node',
                output='screen',
                parameters=[{'use_sim_time': use_sim_time}],
                arguments=['-resolution', '0.05', '-publish_period_sec', '1.0']
            ),

            # 8. 静态 TF 广播
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                arguments=["--x", "0.2", "--y", "0.0", "--z", "0.3", "--roll", "0.0", "--pitch", "0.0", "--yaw", "0.0", "--frame-id", "base_link", "--child-frame-id", "livox_frame"],
            ),

            # 9. 启动 Nav2
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(os.path.join(bring_up_dir,'launch','navigation_launch.py')),
                launch_arguments={
                                  'use_sim_time': use_sim_time,
                                  'autostart': "true",
                                  'params_file': nav2_params_file,
                                  'use_composition': 'False',
                                  'use_respawn': 'False',
                                  'container_name': 'nav2_container'}.items()
            ),

            # 10. 启动 RViz2
            Node(
                package='rviz2',
                executable='rviz2',
                arguments=['-d',rviz_config_file],
                output='screen',
            ),

            # 11. 【新增】启动 explore_lite 自主探索节点 (仅在 use_explore:=true 时启动)
            Node(
                package='explore_lite',
                executable='explore',
                name='explore_node',
                condition=IfCondition(use_explore),
                parameters=[
                    explore_params_file,
                    {'use_sim_time': use_sim_time}
                ],
                remappings=[
                    ('/tf', 'tf'),
                    ('/tf_static', 'tf_static')
                ],
                output='screen',
            ),

            ExecuteProcess(
                cmd=[
                    'bash', '-c', 
                    'while true; do '
                    'sleep 30; '
                    'ros2 run nav2_map_server map_saver_cli -f ~/cod_-rm2026_-navigation/src/cod_bringup/maps/cup26 --occ 0.65 --free 0.25; '
                    'done'
                ],
                output='screen'
            ),
        ]
    )

    return LaunchDescription([
        # # 全局 TF 映射 (适用于多机情况)
        # SetRemap(src='/tf', dst='/robot/tf'),
        # SetRemap(src='/tf_static', dst='/robot/tf_static'),
        declare_use_sim_time,
        declare_slam_params_file,
        declare_nav2_params_file,
        declare_use_explore, # 【新增】声明参数
        load_nodes
    ])