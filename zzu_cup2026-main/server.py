import paho.mqtt.client as mqtt
import json
import os

# 核心：这个名字必须和手机 H5 里的频道名一模一样！
MY_CHANNEL = "Heking_Unique_Map_9999" 
BROKER = "broker.emqx.io"

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        # 获取当前脚本所在目录
        save_dir = os.path.dirname(os.path.abspath(__file__))
        save_path = os.path.join(save_dir, 'markers.json')
        
        # 写入 JSON 文件
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
            
        print(f"\n[🟢 云端数据到达!] ")
        print(f"-> 收到 QR: {len(data.get('QR', []))} 个, Baby: {len(data.get('Baby', []))} 个")
        print(f"-> 文件已生成: {save_path}")
        print("-" * 40)
    except Exception as e:
        print(f"数据解析或保存失败: {e}")

# 指定使用新的 API 版本 2
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_message = on_message

print("=" * 50)
print(f"🚀 云端接收服务已启动！")
print(f"📡 正在监听频道: {MY_CHANNEL}")
print("💡 现在你可以用手机（即使在5G网络下）点击投递了...")
print("=" * 50)

if client.connect(BROKER, 1883, 60) == 0:
    client.subscribe(MY_CHANNEL)
    client.loop_forever()
