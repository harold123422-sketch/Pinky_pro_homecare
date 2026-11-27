"""pinky-lite 이동 지시(/act1/goto) -> Nav2 로 실제 핑키 주행 -> /act1/arrived.

  ros2 run fall_detection act1_goto_bridge --ros-args -p arena:=/절대경로/web/config/arena.json

  /act1/goto     "kitchen" 같은 이름 (arena.json 의 nodes 이름, 또는 home.aliases 의 이름)
  /act1/arrived  "arrived:kitchen" | "failed:kitchen"
  좌표는 arena.json 그대로(m, 원점=시험장 모서리). 지도(map) 좌표를 시험장 좌표와 맞춰 두어야 한다
  (지도 만들 때 시작 위치를 yaml origin 에 더해 둠: tools/align_map.py).
"""
import json

import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import String


def load_targets(path):
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    nodes = {k: tuple(v) for k, v in cfg.get('nodes', {}).items()}
    for alias, target in cfg.get('home', {}).get('aliases', {}).items():
        if target in nodes:
            nodes.setdefault(alias, nodes[target])
    return nodes


class Act1GotoBridge(Node):
    def __init__(self):
        super().__init__('act1_goto_bridge')
        self.declare_parameter('arena', '')
        self.declare_parameter('frame', 'map')
        self.targets = load_targets(self.get_parameter('arena').value)
        self.frame = self.get_parameter('frame').value
        self.client = ActionClient(self, NavigateToPose, 'navigate_to_pose')
        self.pub = self.create_publisher(String, '/act1/arrived', 10)
        self.create_subscription(String, '/act1/goto', self.on_goto, 10)
        self.current = None          # (name, goal_handle)
        self.get_logger().info(f'이동 브리지 시작. 갈 수 있는 곳: {", ".join(sorted(self.targets))}')

    def on_goto(self, msg):
        name = msg.data.strip()
        if name not in self.targets:
            self.get_logger().warn(f'모르는 장소: {name}')
            self.pub.publish(String(data=f'failed:{name}'))
            return
        if not self.client.wait_for_server(timeout_sec=2.0):
            self.get_logger().error('Nav2(navigate_to_pose)가 안 켜져 있습니다')
            self.pub.publish(String(data=f'failed:{name}'))
            return
        if self.current and self.current[1] is not None:
            self.current[1].cancel_goal_async()       # 새 지시가 오면 이전 이동은 취소
        x, y = self.targets[name]
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = self.frame
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x, goal.pose.pose.position.y = float(x), float(y)
        goal.pose.pose.orientation.w = 1.0
        self.get_logger().info(f'이동 지시: {name} ({x:.2f}, {y:.2f})')
        self.current = (name, None)
        self.client.send_goal_async(goal).add_done_callback(lambda f, n=name: self.on_accepted(n, f))

    def on_accepted(self, name, fut):
        gh = fut.result()
        if not gh.accepted:
            self.get_logger().warn(f'Nav2가 이동을 거절했습니다: {name}')
            self.pub.publish(String(data=f'failed:{name}'))
            return
        self.current = (name, gh)
        gh.get_result_async().add_done_callback(lambda f, n=name: self.on_result(n, f))

    def on_result(self, name, fut):
        status = fut.result().status
        if status == GoalStatus.STATUS_CANCELED:
            self.get_logger().info(f'이동 취소: {name}')
            return
        ok = status == GoalStatus.STATUS_SUCCEEDED
        self.pub.publish(String(data=f'{"arrived" if ok else "failed"}:{name}'))
        self.get_logger().info(f'{"도착" if ok else "실패"}: {name}')


def main(args=None):
    rclpy.init(args=args)
    node = Act1GotoBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

