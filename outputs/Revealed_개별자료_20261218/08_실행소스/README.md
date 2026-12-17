# 실행 소스와 시연 방법

GitHub에서 내려받는 경우 [저장소 루트](../../..)가 실행 소스입니다. 로컬 제출 폴더에는 별도의 실행 사본을 두었습니다. Python 3.12와 Node.js 22가 설치된 Windows에서 저장소 루트로 이동한 뒤 실행합니다.

~~~powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.venv\Scripts\python.exe scripts/classroom_demo.py
~~~

이 노트북에서는 http://127.0.0.1:8018/ 을 엽니다. 다른 PC도 같은 신뢰할 수 있는 네트워크에 있다면 서버를 종료한 뒤 아래 명령을 실행하고 표시된 주소를 사용합니다.

~~~powershell
.venv\Scripts\python.exe scripts/classroom_demo.py --host auto
~~~

교실 실행 방식은 별도 실습 DB를 사용하며 유료 API 호출을 끕니다. 시연 전용 계정을 사용합니다. 시연을 마친 뒤 Ctrl+C로 종료합니다.
