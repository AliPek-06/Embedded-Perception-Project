import rclpy
from rclpy.node import Node

from sensor_msgs.msg import CompressedImage 

from vision_msgs.msg import (
    Detection2DArray,
    Detection2D,
    ObjectHypothesisWithPose
)

import cv2
import numpy as np

from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    HistoryPolicy,
    DurabilityPolicy
)

from ultralytics import YOLO

class ObjectDetector(Node):
    def __init__(self):
        super().__init__('object_detector')

        sensor_qos = QoSProfile(
            history = HistoryPolicy.KEEP_LAST, 
            depth = 1,
            reliability = ReliabilityPolicy.BEST_EFFORT,
            durability = DurabilityPolicy.VOLATILE
        )
        
        # initialise YOLO model 
        self.model = YOLO('yolo11n.pt')
        self.get_logger().info('YOLO model loaded successfully')

        self.frame_count = 0

        # --- publish Detection2DArray 
        self.detection_publisher = self.create_publisher(
            Detection2DArray,
            '/detections',
            sensor_qos
        )

        # --- subscribe to compressed camera images ---
        self.subscription = self.create_subscription(
            CompressedImage,
            '/camera/image_raw/compressed',
            self.image_callback,
            sensor_qos
        )

        self.get_logger().info('Object detector node started')

    def image_callback(self, msg):
        # --- Decompress incoming image
        image = self.decompress_image(msg)

        if image is None:    
            self.get_logger().warning('Failed to decompress image')
            return
    
        self.frame_count += 1

        if self.frame_count % 30 == 0:
            height, width, channels = image.shape
            self.get_logger().info(
                f'Frame: {self.frame_count}: '
                f'{width} x {height}, {channels} channels'
            )

        # run YOLO inference here 
        results = self.run_detection(image)

        # convert YOLO results into ROS messages
        detections =  self.create_detection_message(
            results, 
            msg.header
        )

        # publish detections
        self.publish_detections(detections) 

    def decompress_image(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        return image


    def run_detection(self, image):
        # Implement YOLO inference -- TUNE DURING TESTING!!!
        results = self.model.predict(
            image, 
            verbose=False, 
            imgsz=320, 
            conf=0.50,
            classes=[0,2,3] # placeholders
        )
        return results

    def create_detection_message(self, results, header):
        detection_array = Detection2DArray()
        detection_array.header = header 
        detections = []

        for result in results:
            for box in result.boxes:
                # extract YOLO detection info
                class_id = int(box.cls[0])
                confidence = float(box.conf[0])
                x1, y1, x2, y2 = box.xyxy[0].tolist()

                # create detection message
                detection = Detection2D()
                detection.header = header

                # convert bounding box coordinates
                detection.bbox.center.position.x = (x1 + x2) / 2
                detection.bbox.center.position.y = (y1 + y2) / 2
                detection.bbox.center.theta = 0.0

                detection.bbox.size_x = x2 - x1
                detection.bbox.size_y = y2 - y1

                # create class hypothesis
                hypothesis = ObjectHypothesisWithPose()
                hypothesis.hypothesis.class_id = str(result.names[class_id])
                hypothesis.hypothesis.score = confidence

                detection.results = [hypothesis]

                # add detection to array
                detections.append(detection)
        
        detection_array.detections = detections
        return detection_array

    def publish_detections(self, detections):
        # Publish Detection2DArray
        self.detection_publisher.publish(detections)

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