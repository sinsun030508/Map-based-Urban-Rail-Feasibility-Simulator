# 배포 (AWS EC2 + Docker Compose)

전체를 컨테이너로 띄운다. 바깥에 여는 것은 `web`(nginx) 하나이고 백엔드·DB·Redis 는 compose 내부망으로만 만난다.

```
브라우저 → web(nginx :80) ─ 화면
                          ├ /api /oauth2 /login/oauth2 → backend:9090 → db · redis
                          └ /vworld → api.vworld.kr (키·Referer 를 여기서 붙인다)
```

**이 절차 중 이 PC 에서 시험한 것** — 이미지 빌드, 포트 8088 로 전체 기동, 화면·지도 타일·API·산 판정·계산, 소셜 로그인
시작 주소(11-06).

**EC2 에 실제로 올렸다(11-26, `13f2a34`)** — 2GB 메모리 + 스왑 2G, Ubuntu, VWorld·소셜 키 없이. 확인한 것: 밖에서 화면·API·보안 헤더,
열린 포트는 22·80 뿐(443·3306·3307·6379·9090 은 닿지 않음), 지형 타일 1,312장, 가입하고 노선 계산까지. 켠 직후 메모리 1.5/1.9GB 사용
(스왑 6MB). **서버에서 시험하지 않은 것** — HTTPS, VWorld 지도, 소셜 로그인, 부하.

## 1. 서버 준비

- 메모리 — **프리티어 1GB 는 빠듯하다.** 이 PC 측정으로 백엔드 419MB(`-Xmx384m`) + DB 383MB + Redis 5MB + nginx 8MB ≈ **815MB** 이고,
  여기에 운영체제가 더 든다. 2GB 인스턴스를 쓰거나, 1GB 면 스왑을 먼저 만든다
  ```bash
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  ```
- 보안 그룹 — 22 와 80 만 연다. **3306·6379·9090 은 열지 않는다.** 80 의 유형은 **HTTP** 다(HTTPS 가 아니다 — 함정 참고). 22 의 소스는
  터미널로 SSH 를 쓰면 「내 IP」, **브라우저 터미널(EC2 Instance Connect)** 을 쓰면 AWS 관리형 접두사 목록
  `com.amazonaws.<리전>.ec2-instance-connect` 다(접속이 내 PC 가 아니라 AWS 대역에서 온다). `0.0.0.0/0` 으로 두지 않는다
- Docker 와 Compose 플러그인을 설치한다
  ```bash
  sudo apt-get update -y && sudo apt-get install -y docker.io docker-compose-v2 git
  sudo systemctl enable --now docker && sudo usermod -aG docker $USER   # 터미널을 다시 접속해야 적용된다
  ```

## 2. 코드와 자료

```bash
git clone https://github.com/sinsun030508/Map-based-Urban-Rail-Feasibility-Simulator.git railfeas
cd railfeas
python3 etl/dem_tiles.py     # 지형 타일 36MB. 안 받으면 산 판정만 꺼진다
```

`data/build` 의 CSV 와 큰길 도로망(`road_graph.csv.gz`, 8.2MB)은 저장소에 있다. 해안선(`coastline.csv.gz`, 976KB — 바다 위 새 도로의 다리값)도 저장소에 있어 `./data` 마운트로 같은 폴더에서 읽고(`COAST_FILE`), 없으면 그 기능만 꺼진다(다시 만들려면 `python etl/osm_coast.py`). `data/cache` 는 없다. 도로망 파일이 없으면 정차역을 큰길로 옮기는 일과 트램·BRT·광역급행의 도로 따라가기가 꺼진다(그린 직선으로 센다).

## 3. `.env`

`.env.example` 을 복사해 채운다. **이 파일은 서버에만 둔다.** 배포에 꼭 필요한 값은 아래이고, 없으면 compose 가 멈춘다.

| 키 | 내용 |
|---|---|
| `DB_PASSWORD` | 무작위로 만든다 |
| `JWT_SECRET` | 32바이트 이상 — `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `PUBLIC_URL` | 공개 주소, 끝에 `/` 없이 — `http://서버주소` |

지도와 소셜 로그인을 쓰려면 다음도 채운다.

| 키 | 내용 |
|---|---|
| `VWORLD_KEY` · `VWORLD_REFERER` | 키와, **그 키에 등록한 도메인**(`http://서버주소/`). 비우면 OpenFreeMap 으로 떨어진다 |
| `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` | 콘솔의 리디렉션 URI 에 `PUBLIC_URL/login/oauth2/code/google` 추가 |
| `KAKAO_CLIENT_ID` · `KAKAO_CLIENT_SECRET` | 콘솔의 Redirect URI 에 `PUBLIC_URL/login/oauth2/code/kakao` 추가 |
| `TMAP_APP_KEY` · `TMAP_DAILY_LIMIT` | 「지금 있는 대중교통과 비교」 — SK open API 의 TMAP 대중교통 앱 키. 비우면 버튼이 없다. 상한 기본 10(무료 한도) |

## 4. 띄우기

```bash
docker compose -f docker-compose.yml -f docker-compose.deploy.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.deploy.yml ps
```

첫 기동은 DB 가 시드를 넣느라 1~2분 걸린다. 백엔드는 DB 가 준비될 때까지 기다린다.

**2GB 서버에서는 하나씩 빌드한다** — 터미널이 끊겨도 계속 돌고 기록은 `deploy.log` 에 남는다(11-26 에 이 명령으로 올렸다).

```bash
nohup sh -c 'F="-f docker-compose.yml -f docker-compose.deploy.yml"; docker compose $F build backend && docker compose $F build web && docker compose $F up -d' > deploy.log 2>&1 &
```

```bash
tail -n 12 deploy.log
```

**`git pull && nohup … &` 로 한 줄에 잇지 않는다** — 끝의 `&` 는 `&&` 로 이은 전체를 백그라운드로 보내, 중간의 `git log` 가 페이저를 열다
`Stopped (tty output)` 로 멈추고 빌드가 시작되지 않는다. 코드를 받는 일은 따로 한다.

**관리자 만들기** — 가입한 뒤 DB 에서 올린다(화면에는 첫 관리자를 만드는 길이 없다).

```bash
docker exec -it railfeas-db sh -c 'mysql -uroot -p railfeas -e "UPDATE \`user\` SET role=\"ADMIN\" WHERE email=\"가입한 이메일\""'
```

## 고정 도메인 (DuckDNS)

퍼블릭 IP 는 인스턴스를 껐다 켜면 바뀐다. 무료 도메인 [DuckDNS](https://www.duckdns.org) 에 **부팅할 때마다 새 IP 를 알려** 주소를 고정한다
(탄력적 IP 는 중지한 동안에도 요금이 나가 쓰지 않는다). 서버에서 한 번만 한다.
**아직 서버에서 해 보지 않았다**(11-29) — 스크립트만 이 PC 에서 가짜 응답으로 확인했다.

1. duckdns.org 에 로그인해 이름을 하나 만든다. 화면의 **token** 은 비밀번호처럼 다룬다(채팅·저장소에 적지 않는다).
2. 서버의 `.env` 에 두 줄을 넣는다(`nano ~/railfeas/.env`). `PUBLIC_URL` 도 새 주소로 바꾼다.
   ```
   DUCKDNS_DOMAIN=이름
   DUCKDNS_TOKEN=토큰
   PUBLIC_URL=http://이름.duckdns.org
   ```
3. 한 번 실행해 `DuckDNS 갱신 완료` 가 나오는지 본다.
   ```bash
   bash ~/railfeas/tools/deploy/duckdns.sh
   ```
4. 부팅 때 자동으로 돌게 하고, 바뀐 `PUBLIC_URL` 을 적용한다.
   ```bash
   sudo cp ~/railfeas/tools/deploy/duckdns.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now duckdns
   ```
   ```bash
   cd ~/railfeas && docker compose -f docker-compose.yml -f docker-compose.deploy.yml up -d --force-recreate backend web
   ```

확인은 `systemctl status duckdns --no-pager`. 서비스 파일의 경로는 우분투 기본 계정의 `~/railfeas` 다.

## 5. 지키는 것

- **API 문서는 닫혀 있다**(`SWAGGER_ENABLED: "false"`, 고정). `etl/test_no_secrets.py` 가 본다
- **진짜 VWorld 키는 이미지에 안 들어간다** — 빌드에는 `on` 표시만 넘기고 키는 nginx 환경변수로 들어간다. Vite 는 `VITE_` 값을 코드에 치환하므로
  진짜 키를 빌드에 넘기면 공개되는 JS 에 박힌다
- **`docker compose down -v` 를 쓰지 않는다** — 볼륨이 지워지면 가입 계정과 시나리오가 사라진다
- **로그인은 (이메일, 접속 주소)마다 15분에 10번까지다** — 앞단에 프록시·로드밸런서를 하나 더 두면 접속 주소가 그 장비로 보이니
  `nginx.conf.template` 의 `X-Forwarded-For` 를 함께 고친다
- **가입은 접속 주소마다 한 시간에 10번까지다**(`.env` 의 `SIGNUP_MAX_PER_HOUR` 로 바꾼다. 동시 계산 한도는 `CALC_MAX_CONCURRENT`·`CALC_MAX_PER_USER`) — 중복 이메일(409)도 센다
- **nginx 가 보안 헤더와 속도 제한을 건다**(`frontend/nginx.conf.template`, 11-26) — `X-Frame-Options`·CSP·`nosniff` 와, 접속 주소마다
  API 초당 10(burst 50)·로그인/가입 분당 10(burst 10)·VWorld 타일 초당 30(burst 200). 막히면 `{"message": ...}` 429 다.
  **지도에 새 외부 출처(타일·글꼴)를 붙이면 CSP 의 `img-src`·`connect-src` 에 넣는다** — 안 넣으면 지도가 비고 콘솔에만 위반이 뜬다.
  이 PC 에서 배포 이미지로 띄워 로그인·지도(OpenFreeMap)·저장·계산·인구 3D 까지 CSP 위반 0건을 확인했다
- **HTTPS 는 아직 없다** — 80 만 연다. 로그인 토큰이 평문으로 오가므로 공개 운영 전에 도메인과 인증서(예: certbot)를 붙여야 한다.
  그때 `PUBLIC_URL` 과 소셜 콘솔의 주소도 `https` 로 바꾸고, nginx 에 HSTS(`Strict-Transport-Security`)를 더한다

## 서버 내리고 올리기

명령은 서버 터미널에서 실행한다. 처음 올리는 절차는 이 문서의 1~4절이다.

> **콘솔의 「인스턴스 종료(Terminate)」 와 `docker compose down -v` 는 쓰지 않는다** — 서버 디스크나 가입 계정·시나리오가 지워진다.

| | A. 앱만 끄기 | B. 인스턴스 중지 |
|---|---|---|
| 하는 곳 | 서버 터미널 | AWS 콘솔 |
| 서버 요금 | 계속 나간다 | 멈춘다(디스크 요금은 계속) |
| 퍼블릭 IP | 그대로 | **다시 켜면 바뀐다** |

### A. 앱만 끄고 켜기

내리기

```bash
cd ~/railfeas && docker compose -f docker-compose.yml -f docker-compose.deploy.yml stop
```

올리기

```bash
cd ~/railfeas && docker compose -f docker-compose.yml -f docker-compose.deploy.yml up -d
```

### B. 인스턴스 중지하고 시작하기

**처음 중지하기 전에 한 번** — 스왑이 재부팅 뒤에도 켜지게 한다(`/swapfile` 을 만들어 둔 서버).

```bash
grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**내리기** — EC2 → 인스턴스 → 서버 선택 → 인스턴스 상태 → **인스턴스 중지**. A 의 `stop` 을 먼저 하지 않는다(직접 멈춘 컨테이너는 서버를
켜도 자동으로 올라오지 않는다).

**올리기**

> 「고정 도메인」(위)을 설정한 서버는 **2·3번을 건너뛴다** — 부팅할 때 새 IP 가 알려지고, 5번에서 `http://이름.duckdns.org` 를 연다.

1. **인스턴스 시작** 뒤 새 퍼블릭 IPv4 주소를 확인하고 터미널에 접속한다.
2. `.env` 의 주소를 새 IP 로 바꾼다. 출력이 콘솔의 새 IP 와 같아야 한다.
   ```bash
   cd ~/railfeas && sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=http://$(curl -s https://checkip.amazonaws.com)|" .env && grep '^PUBLIC_URL' .env
   ```
3. 백엔드와 웹을 다시 만든다(빌드는 하지 않는다).
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.deploy.yml up -d --force-recreate backend web
   ```
4. 1~2분 뒤 확인한다 — 컨테이너 4개가 `Up`, `Swap` 2.0Gi, `api 200`.
   ```bash
   docker ps --format '{{.Names}}  {{.Status}}'; free -h | head -3; curl -s -o /dev/null -w 'api %{http_code}\n' http://localhost/api/auth/providers
   ```
5. 브라우저에서 `http://새IP` 를 연다(다시 로그인). 안 열리면 보안 그룹 80 의 소스(「내 IP」)를 다시 지정한다. 소셜 로그인을 쓰면 콘솔의 리디렉션
   주소도 새 주소로 바꾼다.

지도에 노선을 그리면 **건설비 · 예상 이용객 · B/C**를 산출하고, 그 수요에 맞는 교통수단과
정차역을 추천하는 웹 서비스. 예비타당성조사(KDI PIMAC) 방법론을 축소·근사한
개인 프로젝트(8주, 단독 / 학번 202245079 신선호).

핵심 질문은 하나다 — **"이 구간에 지하철이 과한가?"**
같은 노선을 지하철·경전철·트램·BRT·복선전철 × 지하/고가/지상으로 모두 계산해 나란히 보여 준다.

```
12.28km 서울시청~잠실 · 노선 둘레 인구 36.3만 · 예상 이용객 28.2만/일        (2026-11 계산)
  광역급행  고가     6,635억   B/C 6.56  ← 추천
  BRT 고급형 지상      595억   B/C 5.30   (이용객 10.0만 — BRT 보정)
  복선전철  고가     8,484억   B/C 3.73
  지하철    고가   1조1,282억   B/C 1.83   ⚠ 과잉 투자 검토
  경전철    고가     7,131억   B/C 1.53   (이용객 18.7만 — 경전철 보정)
  지하철    지하   1조7,743억   B/C 1.16   ⚠ 과잉 투자 검토
```

**절대값이 아니라 순위를 읽는다.** 수요는 인구·종사자로 한 번 추정하고, 실측이 있는 수단만 그 행을 줄인다 — 경전철 0.66배(우이신설·신림·인천 2호선·의정부·에버라인·김포골드·부산김해·부산 4호선·대구 3호선),
BRT 0.35배(세종 BRT 축, 행복청 2024). 트램은 국내 운영 노선이 없어 **보정하지 못했다.** 이용객은 역 승차·하차를 합한 수라 한 통행을 두 번 세므로,
편익은 그 0.777배(노선 이용자 = 승차 + 환승유입, 서울교통공사 실측)로 센다. 11-08 까지는 이 둘이 빠져 BRT 가 B/C 20 으로 추천됐었다.

B/C 의 비용은 건설비뿐이라 운영비만큼 **높게** 나온다(KDI 예타 사례로 약 0.75~0.79배) — 아래 한계 참고.

## 함정

- **서버 안에서는 200 인데 밖에서 안 열리면 보안 그룹이다** — 80 이 시간 초과이고 443 이 「연결 거부」 면 HTTP 대신 HTTPS 를 허용한 것이다(11-26)
- **퍼블릭 IP 는 인스턴스를 중지했다 켜면 바뀐다** — `PUBLIC_URL` 과 소셜 콘솔 주소가 어긋난다. 「고정 도메인」 을 설정하거나 탄력적 IP 를 붙인다
- **계정에 따라 리전이 하나로 묶여 있다** — 다른 리전에서 「리전 사용 불가」 가 뜨면 콘솔의 「고급 기능」 을 켜야 한다. 배정된 리전에 만들어도 된다
- **`.env` 값 끝의 공백** — compose 는 잘라 주지만 셸에서 `grep | cut` 으로 꺼내 넘기면 그대로 남는다. `frontend/.env` 의 키 끝 공백이
  nginx `rewrite` 의 인자를 늘려 `invalid number of arguments` 로 web 이 재시작을 반복했다(CRLF 도 같다)
- **VWorld 키 없이 띄우면 web 이 안 켜졌다**(11-26 에 고침) — `VWORLD_REFERER` 가 비면 `proxy_set_header Referer ;` 가 되어
  `invalid number of arguments` 였다. 지금은 따옴표로 감싸 빈 값도 된다
- **`/v3/api-docs` 가 200 이어도 문서가 아니다** — nginx 가 모르는 주소를 화면(`index.html`)으로 넘긴 것이다. 백엔드 쪽은 401 이다
- **compose 를 겹쳐 쓰면 `db` 설정이 바뀌어 컨테이너가 다시 만들어진다** — 자료는 이름 붙은 볼륨에 있어 그대로다
