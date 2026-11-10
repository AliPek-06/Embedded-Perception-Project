import rclpy
from rclpy.node import Node

from sensor_msgs.msg import CompressedImage 
import time

class CameraSubscriber(Node):
    def __init__(self):
        super().__init__('camera_subscriber')

        self.frame_count = 0
        self.total_bytes = 0
        self.start_time = time.monotonic()

        self.subscription = self.create_subscription(
            CompressedImage,
            '/camera/image_raw/compressed',
            self.listener_callback,
            10)
        
        self.timer = self.create_timer(5.0, self.report_statistics)

    def listener_callback(self, msg):
        self.frame_count += 1
        self.total_bytes += len(msg.data)

    def report_statistics(self):
        elapsed = time.monotonic() - self.start_time

        if self.start_time == 0:
            return

        average_frame_size = self.total_bytes / self.frame_count
        bandwidth = self.total_bytes / elapsed
        bandwidth_mbps = bandwidth * 8 / 1_000_000

        self.get_logger().info(
            f'Frames: {self.frame_count} | '
            f'Total: {self.total_bytes / 1_000_000:.2f} MB | '
            f'Average frame: {average_frame_size / 1000:.2f} KB | '
            f'Bandiwdth: {bandwidth_mbps:.2f} Mbps'
        )


def main(args = None):
    rclpy.init(args=args)

    camera_subscriber = CameraSubscriber()

    rclpy.spin(camera_subscriber)

    camera_subscriber.destroy_node()
    rclpy.shutdown()


if __name__=='__main__':
    main()