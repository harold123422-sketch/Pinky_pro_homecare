"""pinky-lite 앱 <-> 낙상 감지 연결 노드.

  ros2 run fall_detection act1_pose_bridge
  ros2 run fall_detection act1_pose_bridge --ros-args -p window_s:=6.0 -p lying_frames:=3

  /act1/pose_request  -> /fall_status 를 window_s 초 동안 보고 -> /act1/pose_result (lying | not_lying | timeout)
  /act1/pose_override -> lying / standing 이면 카메라 대신 그 값으로 답함, none 이면 해제
fall_core_node, rosbridge 와 같은 ROS_DOMAIN_ID 에서 실행한다.
"""
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import String

from fall_core.pose_judge import PoseJudge, parse_status


class Act1PoseBridge(Node):
    def __init__(self):
        super().__init__("act1_pose_bridge")
        self.declare_parameter("window_s", 6.0)
        self.declare_parameter("lying_frames", 3)
        self.judge = PoseJudge(self.get_parameter("window_s").value, self.get_parameter("lying_frames").value)
        self.last_status_t = None
        self.pub = self.create_publisher(String, "/act1/pose_result", 10)
        self.create_subscription(String, "/act1/pose_request", self.on_request, 10)
        self.create_subscription(String, "/act1/pose_override", self.on_override, 10)
        self.create_subscription(String, "/fall_status", self.on_status, 10)
        self.create_timer(0.2, self.on_tick)
        self.create_timer(5.0, self.check_feed)
        self.get_logger().info("자세 판정 브리지 시작: /act1/pose_request -> /act1/pose_result")

    def publish(self, result, why):
        self.pub.publish(String(data=result))
        self.get_logger().info(f"자세 판정 결과: {result} ({why})")

    def on_request(self, _msg):
        self.get_logger().info("자세 판정 요청 받음")
        r = self.judge.request(time.monotonic())
        if r:
            self.publish(r, f"강제 {self.judge.override}")

    def on_override(self, msg):
        self.judge.set_override(msg.data)
        self.get_logger().info(f"자세 판정 강제: {self.judge.override}")

    def on_status(self, msg):
        self.last_status_t = time.monotonic()
        d = parse_status(msg.data)
        if d is None:
            return
        r = self.judge.on_status(d)
        if r:
            self.publish(r, "카메라")

    def on_tick(self):
        r = self.judge.tick(time.monotonic())
        if r:
            self.publish(r, "시간 끝")

    def check_feed(self):
        if self.last_status_t is None or time.monotonic() - self.last_status_t > 5.0:
            self.get_logger().warn("/fall_status 가 안 들어옵니다. fall_core_node 와 ROS_DOMAIN_ID 를 확인하세요.")


def main(args=None):
    rclpy.init(args=args)
    node = Act1PoseBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
