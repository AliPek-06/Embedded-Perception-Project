import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image 

class CameraSubscriber(Node):
    def __init__(self):
        super().__init__('camera_subscriber')

        self.frame_count = 0

        self.subscription = self.create_subscription(
            Image,
            '/camera/image_raw',
            self.listener_callback,
            10)
        self.subscription

    def listener_callback(self, msg):
        self.frame_count += 1

        if self.frame_count % 30 == 0:
            self.get_logger().info(
                f'Frame: {self.frame_count} | '
                f'Width: {msg.width} | '
                f'Height: {msg.height}'
            )


def main(args = None):
    rclpy.init(args=args)

    camera_subscriber = CameraSubscriber()

    rclpy.spin(camera_subscriber)

    camera_subscriber.destroy_node()
    rclpy.shutdown()


if __name__=='__main__':
    main()