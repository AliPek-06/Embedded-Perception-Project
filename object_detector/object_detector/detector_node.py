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

import time
import csv
import os


class ObjectDetector(Node):
    def __init__(self):
        super().__init__('object_detector')

        sensor_qos = QoSProfile(
            history = HistoryPolicy.KEEP_LAST, 
            depth = 1,
            reliability = ReliabilityPolicy.BEST_EFFORT,
            durability = DurabilityPolicy.VOLATILE
        )

        self.timing_samples = {
            'decode': [],
            'inference': [],
            'conversion': [],
            'publish': [],
            'total': []
        }
        
        # initialise YOLO model 
        self.model = YOLO('yolo11n.pt')
        self.get_logger().info('YOLO model loaded successfully')

        self.frame_count = 0
        self.throughput_start = time.perf_counter()

        # distance measurements
        self.declare_parameter('imgsz', 320)
        self.declare_parameter('test_distance_m', -1.0)

        self.imgsz = self.get_parameter('imgsz').value
        self.test_distance = self.get_parameter('test_distance_m').value

        ## CSV measurement file
        self.csv_file = 'detection_range.csv'

        file_exists = os.path.isfile(self.csv_file)

        self.csv_handle = open(self.csv_file, 'a', newline='')
        self.csv_writer = csv.writer(self.csv_handle)

        if not file_exists:
            self.csv_writer.writerow([
                'imgsz',
                'distance_m',
                'detected',
                'detection_count',
                'classes',
                'average_confidence',
                'average_bbox_width_px'
            ])

        # --- publish Detection2DArray 
        self.detection_publisher = self.create_publisher(
            Detection2DArray,
            '/detections',
            sensor_qos
        )

        self.debug_image_publisher = self.create_publisher(
            CompressedImage,
            '/detections/image/compressed',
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

        ## ---- Log timings ----
        callback_start = time.perf_counter()

        # Decompress incoming image
        start = time.perf_counter()
        image = self.decompress_image(msg)
        decode_time = time.perf_counter() - start

        if image is None:    
            self.get_logger().warning('Failed to decompress image', throttle_duration_sec=10.0)
            return

        # YOLO inference
        start = time.perf_counter()
        results = self.run_detection(image)
        inference_time = time.perf_counter() - start
        self.record_measurements(results) # measurements

        self.publish_debug_image(results, msg.header)

        # Convert detections
        start = time.perf_counter()
        detections = self.create_detection_message(results, msg.header)
        conversion_time = time.perf_counter() - start

        # Publish detections
        start = time.perf_counter()
        self.publish_detections(detections)
        publish_time = time.perf_counter() - start

        # Total callback time
        total_time = time.perf_counter() - callback_start


        # store timings in milliseconds
        self.timing_samples['decode'].append(decode_time * 1000)
        self.timing_samples['inference'].append(inference_time * 1000)
        self.timing_samples['conversion'].append(conversion_time * 1000)
        self.timing_samples['publish'].append(publish_time * 1000)
        self.timing_samples['total'].append(total_time * 1000)
    
        self.frame_count += 1

        if self.frame_count % 100 == 0:
            self.log_average_timings()


    def log_average_timings(self):
        self.get_logger().info('--- Average timings (100 frames) ---')

        elapsed = time.perf_counter() - self.throughput_start
        throughput = 100 / elapsed

        for stage, samples in self.timing_samples.items():
            if not samples:
                continue

            average = sum(samples) / len(samples)
            self.get_logger().info(f'{stage.capitalize()}: {average:.2f} ms')
            samples.clear()  
               
          
        self.get_logger().info(f'Actual throughput: {throughput:.2f} FPS')
        self.throughput_start = time.perf_counter()
        self.frame_count = 0
    

    def decompress_image(self, msg):
        np_arr = np.frombuffer(msg.data, np.uint8)
        image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        return image


    def run_detection(self, image):
        # Implement YOLO inference -- TUNE DURING TESTING!!!
        results = list(self.model.predict(
            image, 
            verbose=False, 
            imgsz=self.imgsz, 
            conf=0.50,
            classes=[0,2,3] # placeholders
        ))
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

    def record_measurements(self, results):
        # --- records measurements for distance
        confidences = []
        bbox_widths = []
        detected_classes = []

        for result in results:
            for box in result.boxes:
                class_id = int(box.cls[0])
                confidence = float(box.conf[0])
                x1, y1, x2, y2 = box.xyxy[0].tolist()

                confidences.append(confidence)
                bbox_widths.append(x2-x1)
                detected_classes.append(str(result.names[class_id]))

        detected = len(confidences) > 0

        average_confidence = (
            sum(confidences) / len(confidences) if detected else 0
        )

        average_bbox_width = (
            sum(bbox_widths) / len(bbox_widths) if detected else 0
        )

        self.csv_writer.writerow([
            self.imgsz,
            self.test_distance,
            detected,
            len(confidences),
            ';'.join(detected_classes),
            round(average_confidence, 4),
            round(average_bbox_width, 2)
        ])

        self.csv_handle.flush()

    def publish_debug_image(self, results, header):
        if not results:
            return

        # Draw YOLO bounding boxes and labels
        annotated_image = results[0].plot()

        # encode image as JPEG
        success, encoded_image = cv2.imencode(
            '.jpg',
            annotated_image
        )

        if not success:
            self.get_logger().warning('Failed to enode debug image')
            return

        # create ROS compressed image message
        debug_msg = CompressedImage()
        debug_msg.header = header
        debug_msg.format = 'jpeg'
        debug_msg.data = encoded_image.tobytes()

        self.debug_image_publisher.publish(debug_msg)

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
        detector.csv_handle.close()
        detector.destroy_node()
        rclpy.shutdown()

if __name__=='__main__':
    main()