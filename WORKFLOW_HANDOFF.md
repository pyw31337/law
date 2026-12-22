# Workflow handoff

Canonical handoff: https://github.com/pyw31337/macmini-workflow-handoff

## 공식 법률 원장

- legal-archive.yml은 세 시간마다 :50 UTC에 국가법령정보센터, 공식 법원 자료와 공공데이터를 수집한다. 스냅숏은 law의 legal 브랜치에 기록한다. GitHub는 기존 공식 원장의 예비 수집 경로다.
- 뉴스보드는 뉴스·보도 원장을 소유하고 파생 법률 콘텐츠를 관리한다. 법률 공식 현황은 렛츠로 legal 브랜치의 SHA로 받아 쓴다.
- 롤백은 공식 소스 예약과 판결 보도 예약의 중복 여부를 대조한 뒤 수집 담당을 복원한다.

- iMac reads the official legal branch at 04:54, 10:54, 16:54 and 22:54 KST through com.lets.law-official-mirror. The job checks the registered external volume UUID and the official ID counts before moving its local latest link. Identical files are hard-linked between disk generations. The repository and the previous verified snapshot stay available during a network failure.
- Local data analysis can point LETSLAW_LEGAL_ROOT at the current official-mirror/latest/legal/v1. Disabling the iMac LaunchAgent stops the local mirror without changing the official Git branch or the previous vault data.
- iMac 은 매일 03:00 KST 에 `com.lets.law-local-collect`(scripts/legal/local_collect.sh)로 판례·결정례·법령을 직접 받아 legal 브랜치에 올린다. GitHub 러너가 국내 기관에 접속하지 못하는 날의 예비 경로다. 설치: `cp scripts/legal/com.lets.law-local-collect.plist ~/Library/LaunchAgents/ && launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.lets.law-local-collect.plist`. 로그: `~/Library/Logs/letslaw-local-collect.log`. 외부 의존 지점: law.go.kr, github.com. 볼트는 쓰지 않는다.
