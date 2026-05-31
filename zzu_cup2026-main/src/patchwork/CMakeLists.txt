cmake_minimum_required(VERSION 3.16)
project(patchworkpp)

# 寻找 ROS 2 依赖
find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(rclcpp_components REQUIRED)
find_package(sensor_msgs REQUIRED)
find_package(nav_msgs REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(tf2_ros REQUIRED)

# 寻找核心算法所需的 Eigen3
find_package(Eigen3 REQUIRED)

# 将算法核心与 ROS 2 节点编译为同一个共享库
add_library(gseg_component SHARED 
  src/patchworkpp.cpp
  src/GroundSegmentationServer.cpp
)

target_compile_features(gseg_component PUBLIC cxx_std_20)

# 指定头文件目录
target_include_directories(gseg_component PUBLIC 
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>
)

# 链接 Eigen3（去掉 PUBLIC，与 ament_target_dependencies 保持纯文本语法一致）
target_link_libraries(gseg_component Eigen3::Eigen)

# 链接 ROS 2 依赖
ament_target_dependencies(gseg_component
  rclcpp
  rclcpp_components
  nav_msgs
  sensor_msgs
  geometry_msgs
  tf2_ros
)

# 注册为 ROS 2 Component Node
rclcpp_components_register_node(gseg_component 
  PLUGIN "patchworkpp_ros::GroundSegmentationServer" 
  EXECUTABLE patchworkpp_node
)

# 安装规则
install(TARGETS gseg_component 
  ARCHIVE DESTINATION lib
  LIBRARY DESTINATION lib
  RUNTIME DESTINATION lib/${PROJECT_NAME}
)

install(DIRECTORY include/ DESTINATION include)
install(DIRECTORY launch rviz DESTINATION share/${PROJECT_NAME}/)

ament_package()
