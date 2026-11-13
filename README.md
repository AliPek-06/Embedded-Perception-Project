# Embedded Perception
## Ali Pek
### Overview
Object detection system that drives a pan-tilt servo rig to keep objects in frame.
Runs on a Raspberry Pi 5 and uses the Raspberry Pi Camera Module 3. 
The camera, detector and servo controller run as separate ROS2 nodes. 
Detection can run on either a laptop or Raspberry Pi.

---
## Architecture
The system is three nodes:
- the **camera node** publishes images
- the **object detector node** (Ultralytics YOLO nano) subscribes to the images and publishes detections 
- the **servo controller node** subscribes to the detections and moves the pan-tilt rig to recentre the object

The camera node and the servo controller node both run on the Pi, as they are physically connected to the Pi via CSI ribbon cable and I2C. The detector is the only node that can move between the laptop and the Pi. 

### Topics and messages

---
<p align="center">
  <img src="image.png" width="1000" height="90">
</p>


Standard message types are used rather than custom ones so other ROS2 tools and nodes can consume its messages without changes. 

### Image transport: raw vs compressed

---
`camera_ros` publishes images from the Raspberry Pi Camera Module 3 at a resolution of 800 × 600.

The raw image uses the `bgra8` encoding, which requires 4 bytes per pixel.

**Theoretical raw image size:**
$$800 \times 600 \times 4 = 1,920,000 \text{ bytes/frame}$$

At 30 FPS, the theoretical raw bandwidth is:
$$1,920,000 \times 30 = 57.6 \text{ MB/s} \approx 460.8 \text{ Mbps} $$

**Measured results:**
Measurements were collected over the Pi-to-VM ROS 2 network connection.

|Metric|Raw|Compressed|
|---|---|---|
|Resolution|800 × 600|800 × 600|
|Encoding|BGRA8|JPEG|
|Average frame size|1.92 MB|~114 KB|
|Measured FPS|~4 FPS|~30 FPS|
|Bandwidth|~60 Mbps|~27.25 Mbps|

**Decision: Compressed image transport**
Compressed transport was selected because it provides a substantially higher received frame rate while using less network bandwidth. The link only delivered ~60 Mbps, raw needs ~460, and compressed needs ~27. Raw cannot fit, compressed fits comfortably.

Although JPEG encoding and decoding introduce additional CPU overhead, this trade-off is preferable for the Pi-to-VM architecture. The decoding cost takes only ~1.00 ms out of about 20 ms, roughly 5% of the callback. 


JPEG is a lossy compression format, meaning some image quality is sacrificed to reduce file size. 

> [!tip] Important 
> Later when the detector runs on the Pi, frames will never cross the network and compression would just add CPU work on both ends for no benefit. Thus the decision would be to use raw images rather than compressed.

**Compression efficiency:**
- Compression ratio: approximately 16.9:1
- Bandwidth reduction (based on theoretical raw bandwidth): approximately 94.1%

_Note: Raw bandwidth is theoretically calculated, whereas the raw and compressed FPS and measured bandwidth figures are based on observations over the network. Bandwidth measurements represent image payload estimates and exclude ROS 2/DDS overhead._

### Detection
---
Detection utilises model YOLO11n through the Ultralytics framework to perform real-time object detection on incoming camera frames. 
#### Processing pipeline
1. **Image subscription:** Subscribes to `/camera/image_raw/compressed` using `sensor_msgs/msg/CompressedImage`
2. **Image decoding:** Decompresses incoming JPEG frames using OpenCV into a BGR image
3. **Object detection:** Runs YOLO11n on the decoded image
4. **Detection filtering:** Filters detections by confidence and selected COCO classes
5. **Message conversion:** Converts YOLO bounding boxes and classification results into ROS2 `vision_msgs/msg/Detection2DArray` messages
6. **Publishing:** Publishes detection results to `/detections`

#### Configuration
|Parameter|Value|
|---|---|
|Model| YOLO11n|
|Input resolution| $800 \times 600$ |
|Inference image size (imgsz) | 320 |
| Confidence threshold | 0.50 (To be tuned) |
| Input topic | `/camera/image_raw/compressed` | 
| Output topic | `/detections` |
| COCO classes | Person (0), Car (2), Motorcycle (3) (to be tuned) |
| QoS reliability | Best effort |
| QoS depth | 1 | 

#### Performance measurements
Measured from the timestamps between successive 100-frame averages. 
Steady state, mean of 5 100-frame windows, first window excluded (warm-up)

| imgsz         | 320 | 640 | Pi (for later)
| ------------- | --- | --- | --- |
| Decode        | 1.00 ms | 1.00 ms  | |
| Inference     | 19.41 ms| 62.99 ms | |
| Conversion    | 0.04 ms | 0.06 ms  | |
| Publish       | 0.05 ms | 0.05 ms  | |
| Total         | 20.52 ms | 64.10 ms| |
| Capacity      | 49.42 FPS| 15.71 FPS|  |
| Actual Throughput | 29.91 FPS | 15.71 FPS | |

Ran on UTM Ubuntu VM with CPU only, on a 2025 Macbook Air M4 chip, 10 GB of RAM, 4 cores, using ROS2 Jazzy

Each block covers 100 frames;
- with `imgsz=320`, the blocks are about 3.7 seconds apart. The capacity is ~50 FPS but the actual throughput is about 29.9 FPS, meaning the detector is not the bottleneck but rather the camera is. 
- with `imgsz=640`, the blocks are about 6.4 seconds apart. The capacity of the detector is 15.71 FPS, as well as the throughput, meaning with 640 the detector becomes the bottleneck, rather than the camera which processes 30 frames per second. 

The project is made to be able to track objects within a $3 \times 3$ room. 

| metres | 320 | 640 |
|---|---|---|
| 1 | 95 | 95
| 2 | 94 | 95
| 3 | 92 | 94

In the dimensions specified, the inference image size does not matter much as both have similar confidence scores. They both reliably detect a person within the maximum distance of the dimensions. Range beyond 3m is untested.

This project will use `imgsz = 320` rather than 640 as its significantly quicker. This does give up more accurate inference for quicker inference, which is preferred as an accurate detector is redundant if its too slow to track the object. Additionally, later on when detection is moved onto the Pi's CPU, inference will be slower so speed is favoured over accuracy. 

---
### Hardware
| Component | Role |
|---|---|
| Raspberry Pi 5 Model B 8GB | Computing platform that runs the ROS2 nodes, handles camera communication and controls the servo rig |
| Raspberry Pi 5 Active Cooler | Prevents thermal throttling when running YOLO on Pi |
| Raspbeery Pi Camera Module 3 | Captures live video frames for the object detection system | 
| Jumper Wire 20cm Ribbon (F/F) | Connects the PCA9685 servo driver to the Raspberry Pi's GPIO pin for I2C communication and power | 
| USB to 2.1mm Male Barrel Jack Cable -- 22AWG | Supplies power to the PCA9685 through a power source | 
| Raspberry Pi 64GB A2-Class micro SD card | Storage for the Raspbeery Pi OS, ROS2 installation, project files and dependencies |
| Mini Pan-Tilt Kit | Holds the camera and uses two servos to provide horizontal (pan) and vertical (tilt) movement |
|Adafruit 16-Channel 12-bit PWM/Servo Driver - I2C interface - PCA9685| Generates PWM signals to control the pan and tilt servos, using I2C communication with the Raspberry Pi |


### Software stack
| Component | Why |
|---|---|
| Ubuntu Server 24.04 | ROS2 isn't packaged for Raspberry Pi OS compared to Ubuntu |
| ROS2 Jazzy | The robotics middleware. Provides communication infrastructure, tools, and libraries that allow seemless data exchange | 
| camera_ros | Works with ROS image compression, built from source on Ubuntu |
| UTM Ubuntu VM | free and open source, rather than using Docker which doesn't run Linux containers natively  |
| Ultralyticts YOLO (nano model) | Offers a good balance of detection accuracy, speed and ROS2 integration | 
| PCA9685 driver | PCA9685 has its own PWM generation hardware and frees up Raspberry Pi resources. Additionally used to control the servo's for the pan-tilt | 
| vision_msgs | Provides standard messages types for communicating object detection and other vision-related results between nodes |

### Architecture