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

연결 및 HA Stop 전송 후에는 상체·다리·책상 위치를, 위치값 변경 후에는 해당 축을 1·3·7·15·30초 뒤에 조회합니다. Refresh positions 버튼은 세 위치를 즉시 한 번 조회합니다. 응답이 없으면 마지막 수신값이 유지됩니다.

Table position(V14)은 책상 위치 후보값(0~850)을 단위 없이 표시하는 읽기 전용 센서입니다. 리모컨으로 방향과 실제 범위를 확인하세요.

Connection이 켜지면 물리 리모컨을 사용하여 Upper angle(V11), Leg angle(V13), Mood light(V52), Speaker(V61)가 실제 상태와 일치하는지 확인하세요. 침대가 보내기 전에는 값이 미확인입니다. 연결이 끊기면 값을 지우며 재접속 시 명령을 재전송하지 않습니다.

Stop 버튼은 V41에 1을 전송합니다. 모델별 핀 호환성을 확인하기 전에는 누르지 마세요. 전송 성공은 실제 정지를 보장하지 않습니다. 물리 리모컨을 항상 사용할 수 있게 두세요. 이동 및 자세 설정은 지원하지 않습니다.

## 개발 확인

- Python 3.13에서 `python3 -m unittest discover -s tests -v`로 루프백 TCP 테스트를 실행합니다.
- Home Assistant 2025.4.4가 설치된 가상환경에서 `python -m tests.ha_smoke`로 임시 설정 등록과 엔티티 생성 및 해제를 검사합니다.
