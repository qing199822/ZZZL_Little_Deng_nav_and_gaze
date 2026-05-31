import os
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    bring_up_dir = get_package_share_directory('cod_bringup')

    # Launch configurations
    namespace = LaunchConfiguration('namespace')
    use_sim_time = LaunchConfiguration('use_sim_time')
    slam = LaunchConfiguration('slam')
    rviz_config_file = os.path.join(bring_up_dir, 'rviz', 'cod_nav.rviz')

    # Declare arguments
    declare_namespace = DeclareLaunchArgument(
        'namespace', default_value='red_standard_robot1',
        description='Robot namespace matching RMU Gazebo simulator')
    declare_use_sim_time = DeclareLaunchArgument(
        'use_sim_time', default_value='true',
        description='Use simulation (Gazebo) clock if true')
    declare_slam = DeclareLaunchArgument(
        'slam', default_value='true',
        description='Run SLAM if true, else use existing map')

    # TF remapping — RMU simulator uses namespaced TF /<ns>/tf
    tf_remaps = [('/tf', 'tf'), ('/tf_static', 'tf_static')]

    # =========================================================
    # 1. ign_sim_pointcloud_tool: Gazebo PointCloud2 -> Velodyne XYZIRT
    #    subscribes: livox/lidar  publishes: velodyne_points
    # =========================================================
    pcd_converter = Node(
        package='ign_sim_pointcloud_tool',
        executable='ign_sim_pointcloud_tool_node',
        name='point_cloud_converter',
        namespace=namespace,
        output='screen',
        parameters=[{
            'pcd_topic': 'livox/lidar',
            'n_scan': 32,
            'horizon_scan': 1875,
            'ang_bottom': 7.0,
            'ang_res_y': 1.0,
        }],
        remappings=tf_remaps,
    )

    # =========================================================
    # 2. point_lio: LiDAR-inertial odometry (Velodyne mode)
    #    subscribes: velodyne_points, livox/imu
    #    publishes: aft_mapped_to_init, cloud_registered
    # =========================================================
    point_lio = Node(
        package='small_point_lio',
        executable='small_point_lio_node',
        name='small_point_lio',
        namespace=namespace,
        output='screen',
        parameters=[
            PathJoinSubstitution([
                FindPackageShare('small_point_lio'),
                'config', 'sim_velodyne.yaml',
            ])
        ],
        remappings=tf_remaps,
    )

    # =========================================================
    # 3. loam_interface: lidar_odom -> odom frame
    #    subscribes: aft_mapped_to_init, cloud_registered
    #    publishes: lidar_odometry (odom frame), registered_scan
    #    base_frame="chassis" — RMU robot URDF root frame
    # =========================================================
    loam_interface = Node(
        package='loam_interface',
        executable='loam_interface_node',
        name='loam_interface',
        namespace=namespace,
        output='screen',
        parameters=[{
            'state_estimation_topic': 'aft_mapped_to_init',
            'registered_scan_topic': 'cloud_registered',
            'odom_frame': 'odom',
            'base_frame': 'chassis',
            'lidar_frame': 'front_mid360',
        }],
        remappings=tf_remaps,
    )

    # =========================================================
    # 4. sensor_scan_generation: publish odometry + TF
    #    subscribes: lidar_odometry, registered_scan
    #    publishes: odometry, sensor_scan, TF odom->chassis
    # =========================================================
    sensor_scan_gen = Node(
        package='sensor_scan_generation',
        executable='sensor_scan_generation_node',
        name='sensor_scan_generation',
        namespace=namespace,
        output='screen',
        parameters=[{
            'lidar_frame': 'front_mid360',
            'base_frame': 'chassis',
            'robot_base_frame': 'gimbal_yaw',
        }],
        remappings=tf_remaps,
    )

    # =========================================================
    # 5. Static TF: base_link -> chassis (identity)
    #    Bridges Nav2's base_link to the RMU robot's URDF tree
    # =========================================================
    static_tf_base_link_to_chassis = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        namespace=namespace,
        arguments=[
            '--x', '0.0', '--y', '0.0', '--z', '0.0',
            '--roll', '0.0', '--pitch', '0.0', '--yaw', '0.0',
            '--frame-id', 'base_link',
            '--child-frame-id', 'chassis',
        ],
        remappings=tf_remaps,
    )

    # =========================================================
    # 6. slam_toolbox (optional, controlled by slam param)
    # =========================================================
    slam_toolbox = Node(
        package='slam_toolbox',
        executable='async_slam_toolbox_node',
        name='slam_toolbox',
        namespace=namespace,
        output='screen',
        condition=IfCondition(slam),
        parameters=[
            os.path.join(bring_up_dir, 'params', 'gazebo_mapper_params_online_async.yaml'),
            {'use_sim_time': use_sim_time},
        ],
        remappings=tf_remaps,
    )

    # =========================================================
    # 7. fake_vel_transform: cmd_vel_smoothed -> cmd_vel + TF
    #    !!! odom_topic must be lowercase "odometry" to match
    #        sensor_scan_generation's output !!!
    # =========================================================
    fake_vel_transform = Node(
        package='fake_vel_transform',
        executable='fake_vel_transform_node',
        name='fake_vel_transform',
        namespace=namespace,
        output='screen',
        parameters=[{
            'use_sim_time': use_sim_time,
            'input_cmd_vel_topic': 'cmd_vel_smoothed',
            'output_cmd_vel_topic': 'cmd_vel',
            'odom_topic': 'odometry',
        }],
        remappings=tf_remaps,
    )

    # =========================================================
    # 8. Nav2 stack (controller, planner, BT, velocity_smoother)
    # =========================================================
    nav2 = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(bring_up_dir, 'launch', 'navigation_launch.py')
        ),
        launch_arguments={
            'namespace': namespace,
            'use_sim_time': use_sim_time,
            'autostart': 'true',
            'params_file': os.path.join(
                bring_up_dir, 'params', 'gazebo_multiplenav2_params.yaml'),
            'use_composition': 'False',
            'use_respawn': 'False',
            'container_name': 'nav2_container',
        }.items(),
    )

    # =========================================================
    # 9. RViz (in namespace to match namespaced TF / topics)
    # =========================================================
    rviz = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        namespace=namespace,
        arguments=['-d', rviz_config_file],
        output='screen',
        remappings=tf_remaps,
    )

    return LaunchDescription([
        declare_namespace,
        declare_use_sim_time,
        declare_slam,
        pcd_converter,
        point_lio,
        loam_interface,
        sensor_scan_gen,
        static_tf_base_link_to_chassis,
        slam_toolbox,
        fake_vel_transform,
        nav2,
        rviz,
    ])
