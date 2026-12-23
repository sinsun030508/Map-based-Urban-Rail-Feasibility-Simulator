// `npm test` (node --test, 의존성 없음). React 를 그리지 않고 **소스 모양**만 본다.
//
// 산·물·구역은 **찍은 점(points)과 그려진 선(line)을 함께** 묻는다(12-23). 역을 끼운 선을 points 로 보냈더니 역이 50개를 넘는 노선은 400 이라
// 안내가 사라졌고, 호수 우회 제안이 대부분 없어졌고, 「바꾸기」 가 역을 모두 경유점으로 저장했다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const text = readFileSync(fileURLToPath(new URL('./App.jsx', import.meta.url)), 'utf8');

test('산·물·구역 요청의 첫 인자는 찍은 점, 마지막 인자는 그려진 선이다', () => {
  assert.match(text, /api\.detour\(toRequest\(points\), waterStructure, toRequest\(line\)\)/);
  assert.match(text, /api\.mountain\(toRequest\(points\), 'ELEVATED', toRequest\(line\)\)/);
  assert.match(text, /api\.zoneDetour\(toRequest\(points\), toRequest\(line\)\)/);
});
