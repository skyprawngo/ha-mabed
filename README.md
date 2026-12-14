# ha-mabed

버킷츠 Ma Bed 2 한 대를 Home Assistant에 연결하기 위한 실험용 로컬 통합입니다.
[원본 프로젝트의 Ma Bed 2M+ 통신 규격](https://github.com/hshj1426-droid/mabed/blob/aecb451/docs/PROTOCOL.md)과 Java BedServer를 참고했습니다. 원본 저작권 고지는 LICENSE에 있습니다.
Ma Bed 2에서 같은 프로토콜과 핀을 사용하는지는 확인되지 않았습니다.

## HACS 설치

HACS → 우측 상단 메뉴 → 사용자 지정 저장소에서 https://github.com/skyprawngo/ha-mabed 를 통합 구성 요소(Integration)로 추가합니다. Ma Bed를 다운로드한 뒤 아래 2단계부터 진행합니다.


## HA OS 가상 머신에 설치

1. 압축을 풀고 HA 설정 폴더에 복사해 `/config/custom_components/mabed/manifest.json`이 있는지 확인합니다. 기존 custom_components 폴더는 유지합니다.
2. Home Assistant를 재시작하고 설정 → 기기 및 서비스 → 통합 구성요소 추가에서 Ma Bed를 선택합니다.
3. 침대와 공유할 영문·숫자 32자리 Blynk 토큰과 비어 있는 TCP 포트(기본 8080)를 입력합니다. 새 토큰이 필요하면 로컬에서 `python3 -c 'import secrets; print(secrets.token_hex(16))'`로 만들고 비공개로 보관하세요. HA 설정과 백업에도 저장됩니다.
4. 설정 → 시스템 → 네트워크에서 VM의 LAN IPv4 주소를 확인합니다. 브리지 모드라면 침대가 이 주소로 접속할 수 있어야 합니다. NAT 환경에서는 호스트에서 VM으로 해당 TCP 포트를 전달할 경로가 필요합니다. 서버는 모든 IPv4 인터페이스에서 평문으로 수신하므로 신뢰하는 내부망으로 접근을 제한하고 인터넷에 공개하지 마세요.
5. 침대의 모델과 기존 연결 설정을 먼저 확인하세요. 2M+의 경우 침대 설정 도구에서 Host에 도달 가능한 HA 주소, Port와 SSL Port에 같은 수신 포트, Blynk Token에 위 토큰을 사용합니다. 이 통합에는 침대 Wi-Fi 설정 기능이 없습니다. 기존 앱의 서버 주소를 교체하면 앱 연결이 중단될 수 있습니다.

## 최초 확인

V15에 11·13·14가 들어오면 해당 축을 조회합니다. Refresh positions와 HA Stop 이후에는 세 축을 0.25초 간격으로 조회합니다. 응답이 없는 축만 최대 두 번 더 조회합니다. 조회는 이동이나 정지 명령을 보내지 않습니다.

슬라이더는 요청한 목표값을 우선 표시합니다. 위치 센서는 이동 및 조회 중이거나 응답이 없으면 미확인으로 표시합니다. 속성 feedback은 moving(이동 요청), refreshing(조회 중), received(위치 수신), no_response(응답 없음)를 구분합니다. last_received는 마지막 수신값이고 requested_target은 아직 위치 응답이 없는 목표값입니다. V15 자체는 실제 위치를 알려주지 않습니다.

Table position(V14)은 책상 위치 수신값(0~850, 소수 포함)을 단위 없이 표시하는 읽기 전용 센서입니다. 리모컨으로 방향과 실제 범위를 확인하세요.

Connection이 켜지면 물리 리모컨을 사용하여 Upper angle(V11), Leg angle(V13), Mood light(V52), Speaker(V61)가 실제 상태와 일치하는지 확인하세요. 침대가 보내기 전에는 값이 미확인입니다. 연결이 끊기면 값을 지우며 재접속 시 명령을 재전송하지 않습니다.

Stop 버튼은 V41에 1을 전송합니다. 모델별 핀 호환성을 확인하기 전에는 누르지 마세요. 전송 성공은 실제 정지를 보장하지 않습니다. 물리 리모컨을 항상 사용할 수 있게 두세요. 이동 및 자세 설정은 지원하지 않습니다.

## 개발 확인

- Python 3.13에서 `python3 -m unittest discover -s tests -v`로 루프백 TCP 테스트를 실행합니다.
- Home Assistant 2025.4.4가 설치된 가상환경에서 `python -m tests.ha_smoke`로 임시 설정 등록과 엔티티 생성 및 해제를 검사합니다.

## 위치 제어

기기 화면의 Upper control(0~80°), Leg control(0~45°), Table control(0~850)은 1단위 목표값을 즉시 전송합니다. 책상은 장착된 기기에서만 사용하세요. 세 슬라이더는 현재 연결에서 해당 핀 값이 들어온 후 활성화됩니다. 슬라이더 값은 이동 완료를 보장하지 않습니다. 책상 센서는 소수점 정밀도를 유지합니다.

재연결 시 이전 목표값을 전송하지 않습니다. 이동 전에 주변을 확인하고 물리 리모컨을 준비하세요. Stop은 전체 정지 요청입니다.

## 핀 진단

기기 → 진단 → Pin trace 상태는 마지막 수신 메시지입니다. 속성 recent_events에는 최근 60건을 최신순으로 표시합니다(행당 최대 200자). 통합의 진단 다운로드에는 최근 300건이 시간순으로 포함됩니다. 재시작하면 메모리 기록이 지워집니다. 마지막 수신 상태는 HA 기록 설정에 따라 저장될 수 있습니다.

- UTC 시각, RX(수신) 또는 TX(송신), 메시지 번호, 명령, 핀 번호와 값 순서입니다. 한국 시간은 UTC에 9시간을 더합니다.
- 예를 들어 TX #7 vr 14는 책상 조회, RX #21 vw 14 350은 V14 값 350 수신입니다. 메시지 번호가 조회와 응답을 연결해 주지는 않습니다.
- 인증 후 HARDWARE 및 HW_SYNC의 vw/pw/aw/dw/vr/pr/ar/dr를 기록합니다. 미등록 핀, 중복값, 범위 밖 값도 포함합니다. 숫자가 아닌 필드와 16자를 초과하는 값은 가립니다. 물리 리모컨 정지 자체는 기판이 전송하는 경우에만 보입니다.

## Apple Home / HomeKit Bridge

Include the Upper, Leg and Table covers and the Stop button in HomeKit Bridge.
0–100% maps to 0–80° upper, 0–45° leg and 0–850 table (feet to waist).
Position reports use the last received feedback. Stop on any axis stops all motors.
Apple Home treats the axes as window coverings. Group commands and automations
for blinds can move the bed. Check existing scenes before enabling the covers.
