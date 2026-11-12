import rclpy
from rclpy.node import Node

from sensor_msgs.msg import CompressedImage 

import cv2
import numpy as np

from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    HistoryPolicy,
    DurabilityPolicy
)

class ObjectDetector(Node):
    def __init__(self):
        super().__init__('object_detector')

        camera_qos = QoSProfile(
            history = HistoryPolicy.KEEP_LAST, 
            depth = 1,
            reliability = ReliabilityPolicy.BEST_EFFORT,
            durability = DurabilityPolicy.VOLATILE
        )

        self.frame_count = 0
        # initialise YOLO model here later

        # --- subscribe to compressed camera images ---
        self.subscription = self.create_subscription(
            CompressedImage,
            '/camera/image_raw/compressed',
            self.image_callback,
            camera_qos
        )

        self.get_logger().info('Object detector node started')

    def image_callback(self, msg):
        # --- Decompress incoming image
        image = self.decompress_image(msg)

        if image is None:
            if self.frame_count % 30 == 0: # so the warnings dont pile up for every failed frame
                self.get_logger().warning('Failed to decompress image')
            return
        self.frame_count += 1

        if self.frame_count % 30 == 0:
            height, width, channels = image.shape
            self.get_logger().info(
                f'Frame: {self.frame_count}: '
                f'{width} x {height}, {channels} channels'
            )

        # run YOLO inference here later
        # self.run_detection(image) later

    def decompress_image(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        return image


    # def run_detection(self, image) later
        # Implement YOLO inference

    # def publish_detections(self, results) later
        # Publish Detection2DArray

def main(args = None):
    rclpy.init(args=args)

    detector = ObjectDetector()

    try:
        rclpy.spin(detector)
    except KeyboardInterrupt:
        pass
    finally:
        detector.destroy_node()
        rclpy.shutdown()

if __name__=='__main__':
    main()