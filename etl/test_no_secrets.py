"""
비밀값이 저장소에 올라가지 않는다 — 사람의 주의에 맡기지 않는다.

이미 두 번 올라갔다
  ① 서울 열린데이터광장 키를 `.env.example` 에 적어 올렸다 — 2026-10-29 git 기록을 고쳐 써서 지웠지만
     GitHub 은 옛 커밋을 번호로 한동안 보관한다. **재발급만이 확실하다**
  ② DB 비밀번호가 프로젝트 이름과 같았고 `.env.example`·`docker-compose.yml`·`application.yml`
     에 기본값으로 적혀 있었다 — 비밀번호가 공개돼 있던 셈이다
**값은 출력하지 않는다** — 실패 메시지에는 키 이름과 파일만 적는다.

    cd etl && python -m pytest test_no_secrets.py
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SECRET_NAME = re.compile(r'(PASSWORD|SECRET|KEY|TOKEN)')
EXAMPLES = [ROOT / '.env.example', ROOT / 'frontend' / '.env.example']
ENVS = [ROOT / '.env', ROOT / 'frontend' / '.env']


def env_pairs(path):
    out = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        out.append((k.strip(), v.strip().strip('"').strip("'")))
    return out


@pytest.mark.parametrize('path', EXAMPLES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_예시_파일의_비밀_칸은_비어_있다(path):
    filled = [k for k, v in env_pairs(path) if SECRET_NAME.search(k) and v]
    assert not filled, f'{path.name} 에 값이 적힌 비밀 칸: {filled} — 값은 .env 에만'


@pytest.mark.parametrize('path', ['docker-compose.yml', 'backend/src/main/resources/application.yml'])
def test_비밀값에_기본값이_없다(path):
    # ${X:기본값} · ${X:-기본값} 은 안 된다. 값이 없으면 멈추는 ${X:?안내} 와 ${X} 만 허용
    text = (ROOT / path).read_text(encoding='utf-8')
    bad = re.findall(r'\$\{((?:DB_PASSWORD|JWT_SECRET))(?::-?)(?!\?)[^}]+\}', text)
    assert not bad, f'{path} 에 기본값이 있는 비밀값: {bad}'


def tracked_text_files():
    names = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True,
                           check=True).stdout.decode('utf-8').split('\0')
    for n in names:
        p = ROOT / n
        if not n or not p.is_file() or p.stat().st_size > 5_000_000:
            continue
        try:
            yield n, p.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue


def test_이_PC_의_비밀값이_저장소_파일에_없다():
    secrets = [(path.name, k, v) for path in ENVS if path.exists()
               for k, v in env_pairs(path) if SECRET_NAME.search(k) and len(v) >= 8]
    if not secrets:
        pytest.skip('.env 가 없다 — 이 검사는 키를 가진 PC 에서만 뜻이 있다')
    found = {}
    for name, text in tracked_text_files():
        for env, k, v in secrets:
            if v in text:
                found.setdefault(f'{env}:{k}', []).append(name)
    assert not found, '저장소 파일에 들어간 비밀값(값은 숨김) — ' + ' / '.join(
        f'{key} 파일 {len(files)}개: {", ".join(files[:3])}{" …" if len(files) > 3 else ""}'
        for key, files in sorted(found.items()))


def test_compose_의_포트는_이_PC_에만_연다():
    # 안 묶으면 같은 망의 다른 기기가 root DB·비밀번호 없는 Redis 에 붙는다. Redis 가 6379 로 다 열려 있었는데
    # 이 검사가 없어 몰랐다(11-06)
    text = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
    ports = re.findall(r'^\s*-\s*"?([\d.]*:?\d+:\d+)"?\s*$', text, re.M)
    assert ports, 'compose 에서 포트를 못 찾았다 — 정규식을 고칠 것'
    open_ports = [p for p in ports if not p.startswith('127.0.0.1:')]
    assert not open_ports, f'127.0.0.1 로 묶이지 않은 포트: {open_ports}'


DEPLOY = ROOT / 'docker-compose.deploy.yml'


def test_배포는_web_만_바깥에_연다():
    text = DEPLOY.read_text(encoding='utf-8')
    ports = re.findall(r'^\s*-\s*"([^"]*:\d+)"\s*$', text, re.M)
    assert ports == ['${WEB_PORT:-80}:80'], f'공개 포트가 web 하나가 아니다: {ports}'


def test_배포는_API_문서를_닫는다():
    assert re.search(r'SWAGGER_ENABLED:\s*"false"', DEPLOY.read_text(encoding='utf-8'))


def test_배포의_비밀값은_기본값이_없다():
    text = DEPLOY.read_text(encoding='utf-8')
    for name in ('DB_PASSWORD', 'JWT_SECRET'):
        assert re.search(r'\$\{' + name + r':\?', text), f'{name} 이 없으면 멈춰야 한다'


@pytest.mark.parametrize('folder', ['backend', 'frontend'])
def test_이미지에_env_가_들어가지_않는다(folder):
    ignore = (ROOT / folder / '.dockerignore').read_text(encoding='utf-8').split()
    assert '.env' in ignore


def test_nginx_는_손님이_보낸_주소_헤더를_넘기지_않는다():
    # 백엔드(Spring)는 표준 Forwarded 를 X-Forwarded-For 보다 먼저 믿는다. 그대로 넘기면 손님이 접속 주소를 꾸며
    # 로그인·가입 횟수 제한을 비켜 간다(12-23)
    text = (ROOT / 'frontend' / 'nginx.conf.template').read_text(encoding='utf-8')
    assert re.search(r'^\s*proxy_set_header Forwarded "";', text, re.M)
    assert re.search(r'^\s*proxy_set_header X-Forwarded-For \$remote_addr;', text, re.M)
    # location 이 proxy_set_header 를 하나라도 쓰면 server 단의 것을 통째로 안 물려받는다 — 백엔드로 가는 location 에는 두지 않는다
    blocks = [b for b in re.findall(r'location [^{]+\{([^}]*)\}', text) if 'backend:9090' in b]
    assert blocks and not [b for b in blocks if re.search(r'^\s*proxy_set_header', b, re.M)]


@pytest.mark.parametrize('name', ['SIGNUP_MAX_PER_HOUR', 'CALC_MAX_CONCURRENT', 'CALC_MAX_PER_USER'])
def test_배포가_한도_설정을_백엔드에_넘긴다(name):
    # compose 가 안 넘기면 .env 에 적어도 조용히 안 먹는다(12-23). 기본값은 application.yml 과 같아야 한다
    default = re.search(r'\$\{' + name + r':(\d+)\}',
                        (ROOT / 'backend/src/main/resources/application.yml').read_text(encoding='utf-8')).group(1)
    assert f'{name}: ${{{name}:-{default}}}' in DEPLOY.read_text(encoding='utf-8')
