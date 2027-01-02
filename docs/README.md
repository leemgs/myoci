# myoci docs

> `docs/`는 **Free Oracle Cloud Instance (OCI) · Personal Cloud Lab** 정적 웹 페이지입니다. 메뉴 전환 SPA `index.html` 하나가 Home · Oracle Instance Status · About OCI 세 화면을 보여 주고, 서버의 cron 스크립트가 만든 JSON 두 개를 읽어 인스턴스 현황과 ARM 생성 시도 상태를 표시합니다. 이 문서는 폴더 안 파일들의 관계를 한 장으로 정리한 안내판입니다.

> [!NOTE]
> 이 README는 웹 페이지 본체가 아닙니다. 스크립트 설정과 문제 해결은 루트 [README](../README.md)에 있습니다.

---

## 한눈에 보기

| 항목 | 값 | 근거 |
|---|---|---|
| 본 페이지 | **1개** — `index.html` (메뉴 전환 SPA, 화면 3개) | 루트 README "주요 파일" |
| 직접 접속용 이동 페이지 | **3개** — `home.html`, `oci_status.html`, `about_oci.html` (meta refresh로 `index.html`의 해당 화면으로) | 각 HTML의 `http-equiv="refresh"` |
| 이미지 | `main.gif` (Home 히어로, 약 8초 주기 반복), `main.png` | 루트 README "웹에서 인스턴스 정보 확인" |
| 화면이 읽는 데이터 | `instance-info.json`, `arm-launch-status.json` — **저장소에 없음**(`.gitignore`), 서버에서 생성 | `.gitignore`, `index.html`의 `fetch` |
| 갱신 방식 | GitHub Actions 없음 — 서버 cron이 `script/*.sh` 실행 (예: 2분마다) | 루트 README "사용 방법" |
| 화면 자동 갱신 | 끔 · 30초 · 1분 · **2분(기본)** 선택, 🔄 새로고침 버튼 | `index.html` `#auto-refresh-select` |
| 접근 제한 | 없음 (`config/access.json` 없음) | `docs/` 목록 |

> [!IMPORTANT]
> 두 JSON 파일은 Git에 커밋되지 않습니다. 배포 직후에는 `script/update-instance-info.sh`를 **한 번 직접 실행해야** "OCI 정보 파일을 확인할 수 없습니다" 메시지가 사라집니다(루트 README).

---

## 페이지 맵

| 페이지 / 화면 | `<title>` | 보여 주는 것 |
|---|---|---|
| `index.html` → 🏠 Home (`#home-view`) | Free Oracle Cloud Instance (OCI) · Personal Cloud Lab | 메인 이미지, "목적에 맞는 메뉴를 선택하세요" 안내 — 인스턴스 현황 · About OCI · 자동 ARM 생성 |
| `index.html` → 🖥️ Oracle Instance Status (`#instance-view`) | 〃 | "Oracle 인스턴스 현황": 인스턴스 이름 · 상태 · Shape · OCPU · 메모리 · AD · 생성 시각, 최근 ARM 생성 시도(시도 중 · 용량 부족 · 429 백오프 · 실패 · 성공), Fault Domain, 다음 재시도 시각, 오류 요약, ARM/X86 서버 바로가기 |
| `index.html` → 📘 About OCI (`#about-view`) | 〃 | "무료 티어를 구성하는 세 자원군", 무료 티어 핵심 자원, Public IP와 SSH 접속, 그 밖의 Always Free 서비스, Oracle 공식 참고 링크 |
| `home.html` | Home · Free Oracle Cloud Instance | → `index.html` |
| `oci_status.html` | Oracle Instance Status · Free Oracle Cloud Instance | → `index.html#oracle-instance-status` |
| `about_oci.html` | About OCI · Free Oracle Cloud Instance | → `index.html#about-oci` |

메뉴를 누르면 페이지를 다시 내려받지 않고 화면과 주소만 바뀝니다(루트 README).

---

## 데이터 흐름

```mermaid
flowchart LR
    CRON["⏰ 서버 cron<br/>예: 2분마다"]
    ADD["script/add-arm-instance.sh<br/>ARM 생성 시도 1주기"]
    UPD["script/update-instance-info.sh<br/>oci compute instance list"]
    OCI["OCI API<br/>ap-tokyo-1"]
    MAIL["성공 이메일<br/>s-nail"]
    STATE[("script/data/<br/>log · state · done")]
    AL[("docs/arm-launch-status.json")]
    II[("docs/instance-info.json<br/>공개 가능한 필드만")]
    subgraph WEB["🌐 docs/index.html"]
        ST["Oracle Instance Status 화면<br/>자동 갱신 · 새로고침"]
        HO["Home 화면"]
        AB["About OCI 화면"]
    end
    R["home.html · oci_status.html ·<br/>about_oci.html"]

    CRON --> ADD
    CRON --> UPD
    ADD -- "실행 시작 시 호출" --> UPD
    ADD --> OCI
    UPD --> OCI
    ADD --> STATE
    ADD -- "원자적 기록" --> AL
    ADD -- "성공 시" --> MAIL
    UPD --> II
    AL -- "fetch" --> ST
    II -- "fetch" --> ST
    R -- "meta refresh" --> WEB
```

### ARM 생성 시도 한 주기 (루트 README "동작 방식")

```mermaid
flowchart TD
    S(["cron 실행"]) --> L{"*.done lock 있음?"}
    L -- "예" --> E1(["종료"])
    L -- "아니오" --> B{"429 백오프 대기 중?"}
    B -- "예" --> E2(["이번 주기 건너뜀"])
    B -- "아니오" --> FD["FAULT-DOMAIN-1 → 2 → 3 순서로 launch"]
    FD --> R1["성공: lock · 백오프 초기화 · 이메일"]
    FD --> R2["용량 부족: 3초 뒤 다음 FD"]
    FD --> R3["HTTP 429: 남은 FD 건너뛰고 백오프"]
    FD --> R4["한도 초과: lock 후 중단"]
```

| 연속 429 | 1회 | 2회 | 3회 | 4회 | 5회 이상 |
|---|---|---|---|---|---|
| 대기 시간 | 5분 | 10분 | 20분 | 40분 | 60분(상한) |

근거: 루트 README "429 지수적 백오프" (`BACKOFF_BASE_MIN` 기본 5, `BACKOFF_MAX_MIN` 기본 60).

---

## 기능 카드

| | 기능 | 설명 | 근거 |
|---|---|---|---|
| 🔀 | 메뉴 전환 SPA | 세 화면을 주소만 바꿔 전환, 직접 URL은 해당 화면으로 이동 | 루트 README |
| 🖥️ | 인스턴스 현황 | `instance-info.json`의 이름·상태·Shape·OCPU·메모리·AD·생성 시각 | 루트 README |
| 🚦 | ARM 생성 시도 상태 | `arm-launch-status.json`의 상태·FD·다음 재시도·오류 요약 | 루트 README |
| ⏱️ | 자동 갱신 | 끔/30초/1분/2분 선택, 다음 갱신까지 카운트다운, 새로고침 버튼 | `index.html` |
| 🔗 | 서버 바로가기 | 현황 화면에서 ARM 서버·X86 서버 접속 | 루트 README |
| 📘 | About OCI | Always Free 자원, SSH·네트워크 기본, 주요 무료 서비스, 장단점, 공식 링크 | 루트 README |

---

## 갱신·실행 단계

1. 서버의 `/etc/environment`에 OCI CLI 변수(`OCI_CLI_CONFIG_FILE`, `OCI_CLI_PROFILE`, `OCI_CLI_BIN`, `OCI_REGION`, `OCI_COMPARTMENT_ID`, `OCI_INSTANCE_INFO_FILE`)를 추가합니다 — 개인 키 내용이나 SMTP 비밀번호는 넣지 않습니다.
2. `mkdir -p script/data` 후 `./script/update-instance-info.sh`를 한 번 실행해 `docs/instance-info.json`을 만듭니다.
3. cron에 `add-arm-instance.sh`(및 필요하면 `update-instance-info.sh`)를 2분 간격으로 등록합니다.
4. 웹 서버가 `docs/`를 읽을 수 있고, 스크립트 실행 사용자가 `docs/`에 쓸 수 있는지 확인합니다.
5. 테스트 — `python3 -m pytest -q tests`, `bash -n script/*.sh`, `node --test tests/dashboard.test.js` (실제 OCI 요청·메일 없음).

> [!WARNING]
> `.mailrc`, OCI API 키, SMTP 비밀번호 등 인증 정보는 Git에 커밋하지 마세요(루트 README).

---

## 폴더 트리

```
docs/
├── index.html              메뉴 전환 SPA (Home · Oracle Instance Status · About OCI)
├── home.html               → index.html
├── oci_status.html         → index.html#oracle-instance-status
├── about_oci.html          → index.html#about-oci
├── main.gif                Home 히어로 애니메이션
├── main.png                히어로 정지 이미지
├── README.md               이 안내판
│   (서버에서 생성, .gitignore)
├── instance-info.json      ← script/update-instance-info.sh
└── arm-launch-status.json  ← script/add-arm-instance.sh
```

## 어디서부터 읽을까

1. **현황만 보고 싶다** → `oci_status.html` 주소로 바로 접속.
2. **현황 화면에 오류가 뜬다** → 루트 README "웹에 OCI 정보 파일을 확인할 수 없습니다가 표시될 때".
3. **ARM 생성이 왜 안 되나** → [ARM 생성 시도 한 주기](#arm-생성-시도-한-주기-루트-readme-동작-방식)와 `script/data/add-arm-instance.log`.
4. **화면을 고치고 싶다** → `index.html` (화면 3개와 스크립트가 한 파일에 있음).
