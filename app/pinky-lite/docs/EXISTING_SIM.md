# 기존 시뮬(pinky_sim)에 이 앱 붙이기

기존 시뮬은 그대로 둔다. 이 앱들은 **rosbridge 토픽만** 쓰므로 기존 시뮬이 켜 주는 `ws://<PC>:9090` 에 그대로 붙는다.

```bash
# 1) 기존 시뮬 켜기 (내장 rosbridge 9090)
cd ~/pinky_sim && python3 server_ext.py --host 0.0.0.0
# 2) 이 레포의 앱 서버 (가짜 핑키 없이)
cd ~/pinky-lite && python3 serve.py
# 3) 브라우저
http://<PC>:8080/?ws=ws://<PC>:9090&robot=pinky2
```

## 그대로 되는 것
가스불 on/off, 어르신 응답, 보호자 확인, 중단, 자세 판정 강제, 연기/구조대 인계/직원 도착/쓰러짐/경로 차단(병원), 로그, 관제 화면 전부.
(`world.on_topic` 이 이 토픽들을 이미 받는다.)

## "시뮬 전용" 버튼을 쓰려면 (선택, 3줄)
`/sim/cmd` 를 시뮬이 받게 하려면 `world.py` 의 `World.on_topic` 맨 앞에 추가:
```python
        if topic == '/sim/cmd':
            v = js()
            return self.command(v) if isinstance(v, dict) else {'ok': False}
```
집 지도에 어르신 위치를 보이려면 `World._emit_periodic` 끝에 추가(`/sim/state`):
```python
        self.emit('/sim/state', json.dumps({'t': round(t, 1), 'hour': self.hour, 'gas_on': self.gas_on,
                  'persons': [{'id': p.id, 'label': p.label, 'kind': p.kind, 'x': p.x, 'y': p.y, 'lying': p.lying, 'mode': self.mode}
                              for p in self.persons.values()]}, ensure_ascii=False))
```
패치하지 않아도 앱은 동작한다. 시뮬 전용 버튼이 반응이 없고, 집 지도에 사람이 안 보일 뿐이다.

## 알아 둘 것
- 기존 시뮬의 rosbridge 는 앱이 발행한 토픽을 구독자에게 되돌려 주지 않는다. 그래서 앱은 누른 조작을 "→ 발행 …" 으로 직접 로그에 남긴다(진짜 rosbridge 에서는 되돌아오지만 한 번만 보이게 중복 제거한다).
- 기존 시뮬은 시나리오 시간이 배속(×1~×40)이다. 확인 항목(✓/✗)의 제한 시간은 실시간 기준이라, 시뮬을 ×5 이상으로 돌리면 대부분 통과하고, ×1 이면 느린 항목이 ✗ 로 보일 수 있다. ✗ 는 "버그" 가 아니라 "제한 시간 안에 안 왔다" 는 뜻이니 로그를 같이 본다.
