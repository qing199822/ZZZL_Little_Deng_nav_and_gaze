# COD_RMUL2026_Navigation
## 项目简介

- **运行环境**
  - Ubuntu 22.04
  - ROS2 Humble
  - Livox MID-360
- 基于Nav2框架开发的导航功能包
- 控制器选用MPPI
- Slam_Toolbox同时导航建图
- 单点导航/多点导航
- 定位与地图处理
- 全局/局部路径规划
- 导航控制与状态切换

## 仓库结构
```bash
.
├── cod_bringup                     #Navigation2导航启动文件、机器人运动参数、地图存储、csv多点文件
├── cpp_lidar_filter                #剪裁去除机器人自身点云
├── fake_vel_transform              #TF转换
├── goal_approach_controller        #Nav2控制器wrapper：在接近目标时限制线速度，防止高速冲过目标点
├── pb_nav2_plugins                 #Navigation2插件库，控制机器人执行后退行为
├── pb_omni_pid_pursuit_controller  #PID控制器
├── pointcloud_to_laserscan         #点云转换，pointcloud->laserscan
├── ros2_simple_serial              #串口通信
├── small_point_lio                 #point_lio提供里程计，odom->base_link
└── README.md
```

## 使用说明
### 前置工作
- 安装[Livox SDK2] https://github.com/Livox-SDK/Livox-SDK2 
- 雷达启动包 https://github.com/Livox-SDK/livox_ros_driver2.git 

- 安装 `rosdep`  
   参考官方文档或使用如下命令进行安装：

   ```shell
   sudo apt install python3-rosdep
   sudo rosdep init
   rosdep update
   ```
- 安装依赖
  ```shell
  mkdir ~/COD26
  git clone https://gitee.com/codnavgation/cod_-rm2026_-navigation.git
  cd cod_-rm2026_-navigation 
  rosdep install --from-paths src --ignore-src -r -y
  ```
- 构建方式
  ```shell
  colcon build --symlink
  source install/setup.bash
- 运行方式（启动导航前先启动雷达）
  - 多点导航
  ```shell
  source install/setup.bash
  ```
  - 单点导航
  ```shell
  ros2 launch cod_bringup singlenav_launch.py
  ```

---

这是一份专为新电脑（接收端）准备的配置指南。你可以将其保存为 `README.md` 或者直接按照步骤操作。

由于你使用的是 **MQTT 云端中转方案**，新电脑的配置非常简单：**不需要**内网穿透、**不需要**公网IP，只要能上网就能接数据。

---

# 🤖 异地地图标点接收端 (Ubuntu) 配置指南

本指南用于配置新的 Ubuntu 电脑，使其能够实时接收手机 App 投递的地图标点数据并自动生成 `markers.json`。

## 1. 环境准备

首先，确保系统安装了 Python3 和必要的通讯库 `paho-mqtt`。

打开终端，执行以下命令：
```bash
sudo apt update
sudo apt install python3 python3-pip -y
pip3 install paho-mqtt
```

## 2. 部署接收脚本

在你的工作空间（例如 `~/zzu_cup2026/`）创建一个名为 `mqtt_receiver.py` 的文件，并将以下代码粘贴进去。

> **注意**：如果手机端的频道名有变动，请修改 `MY_CHANNEL` 变量。

```python
import paho.mqtt.client as mqtt
import json
import os

# ================= 配置区 =================
# 必须与手机 App 发送端的频道名保持 100% 一致
MY_CHANNEL = "Heking_Unique_Map_9999" 
# 使用公共免费的云端代理服务器
BROKER = "broker.emqx.io"
# ==========================================

def on_message(client, userdata, msg):
    try:
        # 解析收到的云端数据
        data = json.loads(msg.payload.decode())
        
        # 确定保存路径（当前脚本同级目录）
        save_dir = os.path.dirname(os.path.abspath(__file__))
        save_path = os.path.join(save_dir, 'markers.json')
        
        # 写入 JSON 文件
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
            
        print(f"\n[🟢 云端数据已到达]")
        print(f"-> 来源频道: {msg.topic}")
        print(f"-> 数据详情: QR码({len(data.get('QR', []))}), 宝宝({len(data.get('Baby', []))})")
        print(f"-> 文件保存至: {save_path}")
        print("-" * 40)
    except Exception as e:
        print(f"❌ 数据解析或保存失败: {e}")

# 初始化 MQTT 客户端 (使用最新的 API 版本 2)
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_message = on_message

print("=" * 50)
print(f"🚀 云端接收服务 [已启动]")
print(f"📡 监听频道: {MY_CHANNEL}")
print("=" * 50)

# 连接云端并开始循环监听
try:
    if client.connect(BROKER, 1883, 60) == 0:
        client.subscribe(MY_CHANNEL)
        client.loop_forever()
except KeyboardInterrupt:
    print("\n服务已停止。")
except Exception as e:
    print(f"连接失败: {e}")
```

## 3. 运行服务

在终端中运行脚本：
```bash
python3 mqtt_receiver.py
```
**看到“监听频道...”提示后，不要关闭此终端窗口。**

## 4. 验证测试
1.  确保手机 App 已处于联网状态（5G 或 WiFi 均可）。
2.  在手机端进行标点，点击 **“🚀 云端投递”**。
3.  观察新电脑终端，若出现 `[🟢 云端数据已到达]`，则配置成功！

---

## 🛠️ 常见问题排查

*   **Q: 为什么运行脚本报 `ModuleNotFoundError`？**
    *   A: 请确保执行了 `pip3 install paho-mqtt`。如果是多版本 Python，请尝试 `python3 -m pip install paho-mqtt`。
*   **Q: 手机投递成功，但电脑没反应？**
    *   A: 
        1. 检查 `MY_CHANNEL` 字符串是否完全一致（大小写、下划线）。
        2. 确保电脑能够访问外网。
        3. 检查是否有防火墙拦截了 1883 端口。
*   **Q: 如果我想让这个脚本在后台一直运行怎么办？**
    *   A: 使用 `nohup` 命令：
        ```bash
        nohup python3 mqtt_receiver.py > mqtt.log 2>&1 &
        ```
        这样即使关闭终端，它也会在后台运行，并将日志记录在 `mqtt.log` 中。

---

### 💡 多机同步提示
由于使用的是公共频道，如果你有**两台**电脑同时运行这个脚本，它们会**同时**收到同一份 `markers.json`。这非常适合主备调试（两台电脑数据实时同步）。

