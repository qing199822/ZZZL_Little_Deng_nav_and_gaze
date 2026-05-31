#!/bin/bash

# 第一个窗口：Navigation
gnome-terminal -- bash -c "cd ~/cod_-rm2026_-navigation042/zzu_cup2026; source install/setup.bash; ros2 launch cod_bringup multiplenav_launch.py; exec bash"

# 第二个窗口：Serial SDK
gnome-terminal -- bash -c "cd ~/Downloads/RMserial; source install/setup.bash; ros2 launch serial_def_sdk serial.launch.py; exec bash"

# 第三个窗口：Auto Mapping
gnome-terminal -- bash -c "cd ~/cod_-rm2026_-navigation042/zzu_cup2026/src/auto_mapping; python3 auto_mapping_tf.py; exec bash"
