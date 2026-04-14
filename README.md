# airgrab

URL 하나로 Dataiku 플러그인, 샘플, Nexus 패키지, 일반 파일을 다운로드하고 검수하는 CLI 도구.

## 설치

```bash
pip install -e .
```

## 사용법

```
airgrab <URL> [옵션]
```

### 옵션

| 옵션 | 설명 |
|------|------|
| `-o`, `--output <폴더>` | 저장 폴더 지정 (생략 시 config 기본값) |
| `-V`, `--version-tag <버전>` | 버전 태그 지정 (예: `dss-14.4`). 생략 시 CDN에서 자동 감지 |
| `-e`, `--ext <확장자>` | 확장자 필터 (예: `zip`, `whl,tar.gz`). 생략 시 전부 다운로드 |
| `--repo <레포명>` | Nexus 레포지토리 이름 (Nexus URL일 때 필수) |
| `--verify` | 다운로드 후 검수 실행 |
| `--verify-only` | 다운로드 없이 검수만 실행 |
| `--version` | 버전 출력 |

## URL 자동 감지

URL만 던지면 타입을 자동으로 판단합니다.

```
URL 입력
  │
  ├─ 패턴 힌트
  │   ├─ cdn.downloads.dataiku.com/dss-plugins → CDN 플러그인
  │   ├─ cdn.downloads.dataiku.com/dss-samples → CDN 샘플
  │   └─ :8081 또는 /repository/ → Nexus (API 프로브 확인)
  │
  └─ 라이브 프로브 (HEAD 요청)
      ├─ Content-Type: zip/jar/tar → 단일 파일 다운로드
      ├─ Content-Type: application/json → Nexus API 재확인
      └─ Content-Type: text/html → HTML 디렉토리 인덱스 파싱
```

## 예시

### Dataiku 플러그인 다운로드

```bash
airgrab https://cdn.downloads.dataiku.com/public/dss-plugins/
```

버전을 지정하지 않으면 CDN에서 최신 버전을 자동 감지합니다.

```bash
airgrab https://cdn.downloads.dataiku.com/public/dss-plugins/ -V dss-14.4
```

특정 버전을 받고 싶으면 `-V`로 지정합니다. 버전 형식은 URL마다 다를 수 있고 (`dss-14.4`, `v3.2.1`, `2024.1` 등), 자동 감지는 파일명/디렉토리명에서 숫자 패턴을 찾아 최신을 고릅니다.

### Dataiku 샘플 다운로드 + 검수

```bash
airgrab https://cdn.downloads.dataiku.com/public/dss-samples/ --verify
```

dss-14.4 폴더가 없으면 최신 버전 디렉토리로 자동 폴백합니다. `-V`로 다른 버전 지정도 가능합니다.

### Nexus 패키지 다운로드

```bash
airgrab http://192.168.221.60:8081 --repo shi-proxy -o D:\packages
```

`--repo`는 Nexus URL일 때 필수입니다.

### 일반 HTTP 디렉토리

```bash
airgrab https://some-server/files/
```

HTML 인덱스에서 링크를 파싱해서 전부 받습니다.

```bash
airgrab https://some-server/files/ -e zip
```

ZIP만 받고 싶으면 `-e`로 확장자를 지정합니다.

```bash
airgrab https://some-server/files/ -e whl,tar.gz
```

콤마로 여러 확장자를 지정할 수도 있습니다. `-e`를 생략하면 모든 파일을 받습니다.

### 단일 파일 다운로드

```bash
airgrab https://example.com/archive.zip -o D:\downloads
```

URL이 직접 파일을 가리키면 바로 다운로드합니다.

### 검수만 실행

```bash
airgrab https://cdn.downloads.dataiku.com/public/dss-plugins/ --verify-only
```

이미 받아둔 파일들의 무결성만 확인합니다.

## 검수 항목

| 항목 | 설명 |
|------|------|
| 바이트 비교 | HEAD 요청의 Content-Length와 로컬 파일 크기 비교 |
| ZIP 무결성 | ZIP 파일 압축 해제 테스트 |
| SHA256 | Nexus에서 제공하는 해시와 비교 (CDN은 미제공) |
| 랜덤 샘플 | ZIP 내부 파일 목록 일부 출력 |

## 기본 저장 경로

`--output`을 생략하면 `config.py` 기본값을 사용합니다.

| 타입 | 경로 |
|------|------|
| 플러그인 | `D:\airgrab\plugins` |
| 샘플 | `D:\airgrab\samples` |
| 패키지 | `D:\airgrab\packages` |
| 기타 | `D:\airgrab\downloads` |

## 기타 동작

- 이미 있는 파일은 자동 스킵
- 실패 시 최대 3회 재시도
- rich 라이브러리로 진행바 + 컬러 출력
