#!/usr/bin/env python3
# encoding:utf-8

import rclpy
from rclpy.node import Node
from hbm_img_msgs.msg import HbmMsg1080P
from sensor_msgs.msg import Image
from std_msgs.msg import String
from cv_bridge import CvBridge, CvBridgeError
import cv2
import numpy as np
import time

class FlagRecognitionNode(Node):
    def __init__(self):
        super().__init__('flag_recognition_node')

        # CV 桥接
        self.bridge = CvBridge()

        # 订阅摄像头话题（NV12 格式）
        self.image_sub = self.create_subscription(
            HbmMsg1080P,
            '/camera/image_raw',
            self.image_callback,
            10
        )

        # 发布识别结果（形状字符串）
        self.shape_pub = self.create_publisher(String, '/flag_detection/shapes', 10)

        # 发布调试图像（可选）
        self.debug_pub = self.create_publisher(Image, '/flag_detection/debug_image', 10)

        # 参数配置
        self.min_contour_area = 100
        self.approximation_epsilon = 0.04
        self.show_debug = True

        self.get_logger().info("Flag recognition node started with NV12 input")

    def nv12_to_bgr(self, nv12_data, height, width):
        """将 NV12 数据转换为 BGR 格式（OpenCV 可用）"""
        yuv = np.frombuffer(nv12_data, dtype=np.uint8).reshape((height * 3 // 2, width))
        y = yuv[:height, :]
        uv = yuv[height:, :].reshape(height // 2, width // 2, 2)  # UV 分量是交错的
        uv = cv2.resize(uv, (width, height // 2), interpolation=cv2.INTER_LINEAR)
        y = y.astype(np.float32)
        uv = uv.astype(np.float32)
        bgr = cv2.cvtColor(cv2.merge([y, uv[:, :, 0], uv[:, :, 1]]), cv2.COLOR_YUV2BGR_I420)
        return bgr

    def detect_shapes(self, cv_image):
        """检测图像中的几何形状（三角形、矩形、圆形等）"""
        shapes_detected = []
        debug_image = cv_image.copy()

        gray = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)

        # 形态学操作去噪
        kernel = np.ones((3, 3), np.uint8)
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < self.min_contour_area:
                continue

            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, self.approximation_epsilon * peri, True)
            vertices = len(approx)

            shape = "unknown"
            color = (0, 0, 255)  # 默认红色

            if vertices == 3:
                shape = "triangle"
                color = (255, 0, 0)  # 蓝色
            elif vertices == 4:
                x, y, w, h = cv2.boundingRect(approx)
                aspect_ratio = w / float(h)
                if 0.9 <= aspect_ratio <= 1.1:
                    shape = "square"
                    color = (0, 255, 0)  # 绿色
                else:
                    shape = "rectangle"
                    color = (0, 255, 255)  # 黄色
            elif 5 <= vertices <= 8:
                shape = "polygon"
                color = (255, 255, 0)  # 青色
            elif vertices > 8:
                (x, y), radius = cv2.minEnclosingCircle(cnt)
                circle_area = np.pi * (radius ** 2)
                area_ratio = area / circle_area if circle_area > 0 else 0
                if area_ratio > 0.7:
                    shape = "circle"
                    color = (255, 0, 255)  # 紫色
                else:
                    shape = "complex"
                    color = (0, 165, 255)  # 橙色

            M = cv2.moments(cnt)
            cx = int(M["m10"] / M["m00"]) if M["m00"] != 0 else 0
            cy = int(M["m01"] / M["m00"]) if M["m00"] != 0 else 0

            # 绘制轮廓和标签
            cv2.drawContours(debug_image, [approx], -1, color, 2)
            cv2.putText(debug_image, shape, (cx - 20, cy - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            shapes_detected.append({
                'shape': shape,
                'vertices': vertices,
                'area': area,
                'center': (cx, cy)
            })
            self.get_logger().info(f"Detected: {shape} at ({cx}, {cy}), area: {area:.1f}")

        return shapes_detected, debug_image

    def image_callback(self, msg):
        """图像回调函数：接收 NV12 图像并转为 BGR 后检测形状"""
        try:
            # Step 1: 将 NV12 转换为 BGR（OpenCV 可处理）
            bgr_image = self.nv12_to_bgr(msg.data, msg.height, msg.width)
        except Exception as e:
            self.get_logger().error(f"Failed to convert NV12 to BGR: {e}")
            return

        # Step 2: 检测形状
        shapes, debug_image = self.detect_shapes(bgr_image)

        # Step 3: 发布形状信息
        if shapes:
            shapes_str = "; ".join([f"{s['shape']}({s['vertices']})" for s in shapes])
            self.shape_pub.publish(String(data=shapes_str))
            self.get_logger().info(f"Published shapes: {shapes_str}")

        # Step 4: 发布调试图像（可选）
        try:
            debug_msg = self.bridge.cv2_to_imgmsg(debug_image, "bgr8")
            self.debug_pub.publish(debug_msg)
        except CvBridgeError as e:
            self.get_logger().error(f"CV Bridge error in debug pub: {e}")

        # Step 5: 显示调试图（仅本地测试时有用）
        if self.show_debug:
            cv2.imshow("Flag Recognition - Debug", debug_image)
            cv2.waitKey(1)

    def run(self):
        """运行节点主循环"""
        try:
            rclpy.spin(self)
        except KeyboardInterrupt:
            self.get_logger().info("Shutting down flag recognition node")
        finally:
            if self.show_debug:
                cv2.destroyAllWindows()


def main(args=None):
    rclpy.init(args=args)
    node = FlagRecognitionNode()
    node.run()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()