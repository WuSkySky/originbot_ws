import rclpy
from rclpy.node import Node
from std_srvs.srv import Trigger
from std_msgs.msg import String
import subprocess
import os

class AudioPlayerNode(Node):
    def __init__(self):
        super().__init__('audio_player_node')
        
        # Service to play audio
        self.srv = self.create_service(
            Trigger,
            'play_audio',
            self.play_audio_callback
        )
        
        # Subscriber for audio files
        self.subscription = self.create_subscription(
            String,
            'audio_file',
            self.audio_file_callback,
            10 # Small queue size
        )
        
        # Audio device configuration
        self.audio_device = "hw:1,0"  # 使用你的音效裝置
        
        # Parameter for default sound file
        self.declare_parameter('default_sound', '/root/test.wav')
        self.default_sound = self.get_parameter('default_sound').value
        
        self.get_logger().info('🎵 Audio Player Node Started!')
        self.get_logger().info(f'Audio device: {self.audio_device}')
        self.get_logger().info(f'Default sound: {self.default_sound}')
        self.get_logger().info('Service: /play_audio')
        self.get_logger().info('Topic: /audio_file')

    def play_audio_file(self, filename):
        """Play WAV file using aplay with specific device"""
        try:
            if not os.path.exists(filename):
                self.get_logger().error(f"File not found: {filename}")
                return False
            
            self.get_logger().info(f"Playing: {filename} on device {self.audio_device}")
            
            # 使用指定的音效裝置
            cmd = ['aplay', '-D', self.audio_device, filename]
            
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True,
                timeout=200  # 200秒超時
            )
            
            if result.returncode == 0:
                self.get_logger().info(f"✅ Successfully played: {filename}")
                return True
            else:
                self.get_logger().error(f"❌ aplay error: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            self.get_logger().error("⏰ Playback timed out")
            return False
        except Exception as e:
            self.get_logger().error(f"❌ Playback failed: {str(e)}")
            return False

    def audio_file_callback(self, msg):
        """Handle topic messages"""
        filename = msg.data
        self.get_logger().info(f"Received file request: {filename}")
        success = self.play_audio_file(filename)
        
        if success:
            self.get_logger().info(f"✅ Completed: {filename}")
        else:
            self.get_logger().error(f"❌ Failed: {filename}")

    def play_audio_callback(self, request, response):
        """Handle service calls"""
        self.get_logger().info("Received service call to /play_audio")
        
        # 使用參數中的預設音效檔案
        success = self.play_audio_file(self.default_sound)
        
        response.success = success
        if success:
            response.message = f"Audio played successfully: {self.default_sound}"
        else:
            response.message = f"Failed to play audio: {self.default_sound}"
        
        return response

def main(args=None):
    rclpy.init(args=args)
    node = AudioPlayerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("🛑 Shutting down Audio Player Node")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
