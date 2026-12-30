# Notion 연동과 오류 복구

Notion 동기화는 선택 기능입니다. 로컬 분류와 리뷰는 Notion 설정 없이 트레이의 `로컬 문서 갱신`만으로 사용할 수 있습니다.

[기본 사용 가이드로 돌아가기](../README.md)

## 준비 사항

1. Notion 내부 연결(integration)을 만듭니다.
2. 사용할 데이터베이스를 해당 내부 연결에 연결합니다.
3. `scripts/.env.example`을 `scripts/.env`로 복사합니다.
4. 다음 값을 입력합니다.

```text
NOTION_TOKEN=...
NOTION_DATABASE_ID=...
```

## 데이터베이스 속성

다음 속성이 필요함.

| 이름 | 형식 | 용도 |
| :--- | :--- | :--- |
| `Sync Key` | `rich_text` | 로컬 문서와 Notion 페이지의 영구 연결 |
| 기본 제목 속성 | `title` | 페이지 제목. `Name`, `이름` 등 실제 이름을 자동으로 확인함 |

다음 속성은 선택 사항이며, 데이터베이스에 존재할 때만 전송됨.

| 이름 | 형식 | 용도 |
| :--- | :--- | :--- |
| `Source ID` | `rich_text` | 주제별 원본 구간 식별 |
| `Source Heading` | `rich_text` | 원본 Heading 표시 |
| `날짜` | `date` | 파일명에서 추출한 기록 날짜 |
| `대분류`, `중분류`, `소분류`, `상세 분류`, `세부 태스크` | `select` | 각 단계의 분류 경로 |

- 기본 제목 속성과 `Sync Key`만 있는 데이터베이스에서도 동기화 가능함.
- 위 이름의 속성이 다른 타입으로 생성되어 있으면 업로드 전에 오류로 종료됨.
- 제목 속성의 이름이나 선택 속성 구성을 변경하면 내용이 같은 페이지도 다음 실행에서 다시 반영됨.

`로컬 상대경로` 속성은 사용하지 않습니다. 로컬 경로가 바뀌어도 페이지를 유지할 수 있도록 Sync Key가 페이지 식별을 담당합니다.

## 실행 파일

전체 동기화:

트레이 아이콘을 우클릭하고 `외부 서비스 > Notion > 전체 동기화`를 선택합니다.

이 파일은 로컬 분류를 먼저 실행한 뒤 Daily, Subject, Topic Review를 Notion에 동기화합니다.

최근 Daily note만 빠르게 동기화:

트레이 아이콘을 우클릭하고 `외부 서비스 > Notion > 최근 일지 동기화`를 선택합니다.

기본값은 최근 수정된 일지 1개입니다.

원본 일지 전체만 동기화 (`Subject/`와 `Topic_Reviews/` 제외):

트레이 아이콘을 우클릭하고 `외부 서비스 > Notion > 원본 일지만 동기화`를 선택합니다 (Linux는 `./Log2Topic.sh sync-originals`).

```powershell
.\scripts\run_notion_daily_sync.bat --all-daily
.\scripts\run_notion_daily_sync.bat --recent-daily 2
.\scripts\run_notion_daily_sync.bat Daily_Logs\2026-06\26.06.26.md
```

명령은 프로젝트 루트에서 실행하며, 지정하는 `Daily_Logs/...` 경로는 `Workspace/` 내부 기준입니다.

Daily-only 모드는 `Subject/`, `Topic_Reviews/`와 orphan cleanup을 건너뜁니다.

## 동기화 순서

전체 동기화는 링크가 올바르게 연결되도록 다음 순서를 사용합니다.

1. `Daily_Logs/` 원본을 먼저 업로드합니다.
2. 원본 일지의 Notion URL을 수집합니다.
3. `Subject/` 문서를 업로드하며 `Date/Log` 링크를 Notion URL로 바꿉니다.
4. 하위 `Topic_Reviews/`를 업로드합니다.
5. 상위 종합 리뷰를 업로드하며 하위 리뷰 링크를 Notion URL로 바꿉니다.
6. 더 이상 로컬에 없는 페이지의 정리 계획을 계산합니다.
7. 안전 조건을 통과한 orphan 또는 중복 페이지를 archive합니다.

## Sync Key와 페이지 갱신

- `Sync Key`가 없는 수동 페이지는 Log2Topic 소유 여부를 확인할 수 없어 자동 정리에서 보존됨.
  - 보존된 페이지는 `notion_orphan_cleanup_plan.md`의 `Unmanaged Pages Preserved`에 표시됨.
  - `--allow-large-cleanup`을 사용해도 키 없는 페이지는 archive하지 않음.
- 빈 값·공백·Log2Topic 형식이 아닌 `Sync Key`도 보존됨.
- 로컬에서 사라진 키는 해당 데이터베이스의 동기화 상태에 기록된 Page ID와 일치할 때만 archive 후보가 됨.
  - 상태 기록이 없거나 Page ID가 다르면 키가 있어도 보존됨.
  - 현재 동기화 중인 키의 검증된 중복 페이지는 기존 안전 조건에 따라 정리됨.
  - 대량 정리 비율은 보존된 비관리 페이지를 제외한 관리 페이지 수를 기준으로 계산됨.

Sync Key는 대략 다음 형식을 사용합니다.

```text
daily::{daily identity}
subject::{Source ID}::{category path}
timeline::{category path}
```

문서 제목이나 로컬 폴더가 바뀌어도 Sync Key가 같으면 기존 Page ID 안에서 속성과 블록을 갱신합니다. URL이 유지되므로 다른 페이지에서 연결한 링크도 유지됩니다.

### Heading과 파일명 변경

Source ID는 기록 구간의 식별자입니다. Notion은 문서 종류에 따라 다음 정보를 함께 사용합니다.

| 변경 | 로컬 문서 | Notion 페이지 |
| :--- | :--- | :--- |
| Heading 변경 후 최종 분류 경로 유지 | 같은 ID의 주제 문서와 리뷰를 갱신하고 이전 생성 파일명을 정리 | 기존 주제 Page ID와 URL 유지 |
| 분류 Heading 변경으로 최종 분류 경로 변경 | 같은 ID의 기록을 새 분류로 생성 | 새 주제·리뷰 페이지 생성; 이전 페이지는 전체 동기화의 정리 조건을 통과하면 archive |
| 일지 파일명 또는 원본 폴더 변경 | ID를 유지하며 원본 경로·생성 문서·리뷰 링크 갱신 | Daily는 상대경로가 달라져 새 페이지 생성; 주제는 ID와 분류 경로가 같으면 기존 페이지 유지 |
| 표시용 첫 H1 제목만 변경 | 분류와 구간 경계가 같으면 유지 | 기존 Daily 본문 갱신; 페이지 이름은 파일명을 사용 |

분류용 Heading이 규칙과 맞지 않으면 상위 분류나 미분류로 바뀔 수 있습니다. Heading 변경으로 여러 구간이 합쳐지면 원본 백업 후 대표 Source ID 하나를 남기는 자동 정리가 적용됩니다. 일반적인 제목 수정에는 전체 ID 재구축이 필요하지 않습니다.

최근 일지 동기화만 실행하면 주제·리뷰 갱신과 이전 페이지 정리는 수행하지 않습니다. 변경을 전체에 반영하려면 전체 동기화를 실행하세요. 단계 실패·미해결 링크·대량 삭제 보호 조건이 있으면 이전 페이지 archive는 보류됩니다.

동기화 결과는 `scripts/notion_sync_state.json`에 저장됩니다.

외부 작업공간에서는 해당 작업공간의 `scripts/`에 저장합니다. 캐시는 대상 `database_id`에 연결되며, 다른 데이터베이스를 선택하거나 대상 정보가 없는 이전 버전 상태를 읽으면 저장된 URL·Page ID·해시를 신뢰하지 않고 선택된 DB의 Sync Key를 다시 조회합니다. 따라서 첫 재검증은 내용이 같은 문서도 처리하며, 다른 DB의 URL을 실패 시 대체 링크로 사용하지 않습니다. 같은 DB로 계속 동기화할 때는 기존 변경 감지 최적화를 유지합니다.

- Page ID와 URL
- 마지막 성공 내용 해시
- 참조 이미지 해시
- 미해결 관리 링크
- 렌더링 버전

내용과 이미지가 바뀌지 않은 문서는 다음 실행에서 건너뜁니다. 렌더링 방식이 바뀌면 내부 버전이 올라가 필요한 문서만 다시 업로드합니다.

## 링크 변환

생성 문서의 표준 Markdown 상대 링크는 동기화 과정에서 관리 대상 문서의 Notion URL로 변환합니다. 이전 버전 문서와 원본 일지에 남아 있는 Obsidian `[[...]]` 위키링크도 같은 방식으로 계속 지원합니다.

대상 페이지 업로드가 실패했지만 이전 URL이 sync state에 있으면 마지막 정상 URL을 계속 사용합니다. 한 번도 성공하지 않아 URL이 없는 링크는 표시 텍스트로 남기고 다음 동기화에서 다시 해결합니다.

미해결 링크가 남으면 전체 실행은 부분 실패로 끝나며 orphan cleanup을 수행하지 않습니다.

## Markdown 변환

Notion 렌더러는 다음 형식을 변환합니다.

- Heading과 일반 문단
- 글머리 목록과 번호 목록의 탭 또는 공백 들여쓰기
- Obsidian 콜아웃의 제목과 전체 본문
- 단독 `---` 수평선
- `$$...$$` 블록 수식
- 문장 안의 `$...$` 인라인 수식
- 표준 Markdown 링크와 Obsidian 위키링크
- Obsidian 이미지 링크

Notion API의 블록 수 제한을 넘는 긴 콜아웃이나 목록은 부모 블록을 먼저 만든 뒤 자식을 최대 100개씩 나누어 추가합니다. 중첩 구조는 가능한 한 유지합니다.

## 이미지와 Cloudinary

Obsidian 이미지 형식은 다음과 같이 사용할 수 있습니다.

```markdown
![[image.png]]
![[a.png]]![[b.png]]![[c.png]]
![[a.png]]설명![[b.png]]
```

이미지는 다음 순서로 찾습니다.

1. Vault 기준 상대경로
2. `attachments/`
3. vault 전체에서 같은 파일명 검색

Cloudinary를 사용하려면 `.env`에 다음 값을 추가합니다.

```text
CLOUDINARY_CLOUD_NAME=...
CLOUDINARY_UPLOAD_PRESET=...
```

분류 검토 대시보드는 외부 연결 없이 `http://127.0.0.1:8000`에서만 열립니다. 이 localhost 서버는 Notion 이미지 전송과 관계가 없습니다.

로컬 이미지를 포함한 문서를 Notion에 동기화하려면 Cloudinary 설정이 필요합니다. 자동 터널이나 localhost 이미지 fallback은 사용하지 않습니다. Cloudinary가 없으면 텍스트 전용 문서와 외부 `https://` 이미지 문서는 동기화할 수 있지만, 로컬 이미지를 포함한 문서는 깨진 링크로 성공 처리하지 않고 실패로 기록합니다. 기존 Notion 페이지와 마지막 성공 해시는 유지됩니다.

> **보안 안내 (공개 URL 특성)**: Notion API가 외부 이미지를 페이지에 임베드하려면 Notion 서버가 인증 없이 해당 이미지 URL에 접근할 수 있어야 합니다. 따라서 Cloudinary 비서명(unsigned) 업로드 프리셋으로 업로드된 이미지는 **생성된 URL을 아는 사람은 누구나 접근할 수 있는 공개(public) URL**을 가집니다. 외부 유출에 민감한 기밀·연구 이미지는 Notion 동기화를 사용하지 말고 로컬 전용 모드로만 관리하세요.

Cloudinary가 설정된 상태에서도 이미지 파일을 찾지 못하거나 업로드가 실패하면 해당 문서를 실패로 기록합니다.

Cloudinary에는 검증을 통과한 Vault 내부 이미지 파일만 전송합니다.

- 허용 형식: PNG, JPEG, GIF, WebP, BMP, TIFF, SVG
- 절대경로, `../` 경로 이탈과 URL 인코딩된 경로 이탈은 차단
- symlink나 junction의 실제 위치가 Vault 밖이면 차단
- `.git`, `.obsidian`, `scripts`, `.codex` 등 보호 디렉터리의 파일은 차단
- 확장자와 파일 시그니처가 일치하지 않는 파일은 차단

따라서 `![[scripts/.env]]`나 Vault 밖 파일을 이미지처럼 참조해도 Cloudinary 요청은 실행되지 않습니다. 안전하지 않은 이미지 참조가 발견되면 해당 문서의 동기화만 실패하며 기존 Notion 페이지와 마지막 성공 상태는 유지됩니다. 오류 원인은 `scripts/notion_sync_report.md`에서 확인할 수 있습니다.

### 이미지 캐시

- 새 캐시 항목은 `cloud name`, `upload preset`, 이미지 내용 해시로 구분됨.
  - 계정이나 preset을 바꾸면 같은 이미지라도 새 목적지로 업로드됨.
  - Notion 페이지 내용이 같아도 이미지 목적지 변경은 다음 동기화에 반영됨.
  - 이전 목적지의 캐시 항목은 유지되며, 해당 목적지로 돌아가면 다시 사용할 수 있음.
- 목적지 정보가 없는 이전 캐시는 재사용하지 않고 한 번 다시 업로드함.
  - 기존 캐시는 삭제하지 않으며, 이미 반영된 과거 이미지도 자동 삭제하지 않음.
- 자동·수동 이미지 정리는 현재 `CLOUDINARY_CLOUD_NAME`과 URL의 계정이 일치하는 항목으로 제한됨.
  - 다른 계정이나 계정을 확인할 수 없는 URL은 삭제·미사용 횟수 갱신에서 제외됨.
  - 업로드 목적지가 기록된 캐시는 `CLOUDINARY_UPLOAD_PRESET`까지 일치해야 정리 대상이 됨.
  - 이전 캐시는 URL에서 확인한 계정으로 정리 범위를 판단함.
  - 제외 항목은 정리 리포트의 `Foreign or Unknown Destinations (Preserved)`에 표시됨.

`scripts/cloudinary_cache.json`은 이미지 내용 해시와 Cloudinary URL을 저장합니다.

- 같은 이미지는 다시 분류하거나 동기화해도 재업로드하지 않습니다.
- 파일명이 같아도 이미지 바이트가 바뀌면 새 이미지로 감지합니다.
- 여러 문서가 같은 이미지를 참조하면 업로드 결과를 공유합니다.
- Notion 페이지 반영 전 이미지는 `pending`, 반영 후에는 `committed`로 표시합니다.

### 인라인 data URL 이미지

`![설명](data:image/png;base64,...)`와 같이 일지 안에 이미지 바이트가 포함된 표준 Markdown 이미지도 지원합니다. Base64 또는 퍼센트 인코딩을 해석한 뒤 검증된 이미지를 임시 첨부파일로 만들어 기존 Cloudinary 업로드 경로를 사용합니다. 일지 원문과 Source ID는 수정하지 않으며 임시 파일은 업로드 후 제거합니다.

- 지원 MIME: `image/png`, `image/jpeg`, `image/gif`, `image/webp`, `image/svg+xml`
- 디코딩 후 최대 5 MiB, SVG는 최대 1 MiB
- 이미지 가로·세로 최대 8192 픽셀, 총 1600만 픽셀
- PNG 애니메이션과 WebP 애니메이션은 지원하지 않음
- SVG는 UTF-8의 정적 도형·텍스트·그라데이션·클리핑만 지원하며, 최대 5000개 요소와 깊이 64를 허용
- SVG의 스크립트, 이벤트 속성, HTML 삽입, 외부 이미지·폰트·스타일시트 참조, DTD·엔티티는 차단
- SVG 크기는 픽셀 또는 100% 이하의 백분율만 지원하고, 복잡한 필터·`<use>`·`<style>` 요소는 생략 대상

같은 SVG 보안 검사를 로컬 `.svg` 파일에도 적용합니다. 단순히 파일의 루트가 `<svg>`인 것만으로 업로드하지 않습니다.

지원하지 않는 인라인 형식, 잘못된 인코딩, 크기 제한 초과 또는 안전하지 않은 SVG는 Notion 본문에 `[인라인 이미지 생략]` 안내를 남기고 나머지 내용을 동기화합니다. 인라인 이미지에 필요한 Cloudinary 설정이 없을 때도 안내를 남깁니다. 원래 data URL 전체는 오류 로그나 이미지 상태 파일에 기록하지 않습니다.

검증을 통과한 이미지의 실제 업로드가 실패하면 기존과 같이 해당 문서의 갱신을 중단하여 이전 Notion 페이지와 마지막 성공 상태를 보존합니다. 생략 정책은 인라인 이미지에 적용되며 로컬 파일의 경로 보안 검사를 완화하지 않습니다.

인라인 이미지도 내용 해시로 업로드를 재사용하고, 일지가 참조하는 동안 Cloudinary 정리 대상에서 보호합니다. 코드 블록과 인라인 코드 안의 이미지 예시는 업로드 대상이 아닙니다.

### 자동 정리

전체 동기화의 기본 auto cleanup은 Notion 반영에 실패한 뒤 남은 오래된 `pending` 업로드만 지연 삭제합니다. `committed` 이미지는 자동 삭제하지 않고 report에만 표시합니다.

기본 조건:

```text
CLOUDINARY_CLEANUP_AFTER_SYNC=auto
CLOUDINARY_PENDING_GRACE_DAYS=14
CLOUDINARY_PENDING_MIN_FULL_SYNCS=3
CLOUDINARY_PENDING_MAX_DELETE=10
CLOUDINARY_PENDING_MAX_DELETE_RATIO=0.05
```

실제 삭제에는 다음 인증정보가 필요합니다.

```text
CLOUDINARY_API_KEY=...
CLOUDINARY_API_SECRET=...
```

동기화가 부분 실패했거나 로컬 이미지 참조를 완전히 해석하지 못한 실행에서는 미사용 횟수를 올리거나 삭제하지 않습니다.

모든 미사용 후보를 수동으로 검토하려면 다음 파일을 실행합니다.

```powershell
.\scripts\run_cloudinary_cleanup.bat
```

`committed` 이미지를 포함해 실제 삭제하려면 report를 확인한 뒤 명시적으로 실행합니다.

```powershell
.\scripts\run_cloudinary_cleanup.bat --delete
```

삭제된 이미지는 archive된 과거 Notion 페이지에서도 보이지 않을 수 있습니다.

## 재시도와 부분 실패

조회와 멱등성이 보장되는 요청은 `429`, `5xx`, 타임아웃에서 자동 재시도합니다.

페이지 생성과 블록 추가는 중복 페이지나 블록을 막기 위해 명시적인 `429`만 자동 재시도합니다. `5xx`나 응답 유실처럼 실제 반영 여부가 불확실한 쓰기는 같은 요청을 즉시 반복하지 않습니다.

일부 문서가 실패해도 나머지 문서는 가능한 범위까지 계속 처리합니다. 다음 중 하나라도 남으면 종료 코드 `1`의 `PARTIAL FAILURE`로 끝납니다.

- 페이지 업로드 실패
- 관리 링크 미해결
- 로컬 상태 checkpoint 저장 실패
- orphan cleanup 안전 검사 실패
- cleanup 작업 실패

부분 실패에서는 orphan archive를 건너뛰고 Cloudinary 삭제도 수행하지 않습니다. 원인을 해결한 뒤 같은 배치를 다시 실행하면 성공 해시가 없는 대상을 다시 처리합니다.

## 기존 페이지 갱신 실패 복구

기존 페이지의 새 본문을 추가하다 실패하면 응답으로 ID를 확인한 새 블록은 가능한 범위에서 롤백하고 이전 본문을 유지합니다. 응답이 유실되어 결과를 확정할 수 없으면 성공 해시를 갱신하지 않습니다.

새 본문 추가 후 이전 블록 삭제 단계에서 실패하면 새 본문과 일부 이전 본문이 일시적으로 함께 보일 수 있습니다. 다음 실행에서는 현재 블록 전체를 기준으로 완전한 본문을 다시 구성하고 이전 블록을 정리합니다.

정리 작업 없이 복구 동기화를 먼저 실행하려면 다음 옵션을 사용합니다.

```powershell
.\scripts\run_notion_sync.bat --skip-orphan-cleanup
```

## orphan과 중복 페이지 보호

로컬 분류기는 `Daily_Logs/`에 Markdown 파일이 하나도 없으면 기존 `Subject/`, `Topic_Reviews/`, metadata를 수정하지 않습니다.

Notion orphan cleanup도 archive 전에 계획을 만듭니다. 다음 상황에서는 정리를 차단합니다.

- 활성 로컬 Sync Key가 0개
- archive 후보가 10개 이상이면서 기존 페이지의 20% 이상
- 같은 Sync Key의 정본 페이지를 증명할 수 없는 충돌
- 업로드 또는 관리 링크가 부분 실패한 실행

의도적인 대규모 재분류이고 cleanup 계획을 검토했다면 다음 옵션으로 수량 제한만 한 번 해제할 수 있습니다.

```powershell
.\scripts\run_notion_sync.bat --allow-large-cleanup
```

이 옵션도 정본 충돌이나 업로드 실패에 따른 차단은 해제하지 않습니다.

동일 Sync Key 페이지가 여러 개면 sync state에 저장된 Page ID를 먼저 정본으로 유지합니다. state가 정본을 가리키지 않고 후보가 여러 개라면 어느 페이지도 자동 archive하지 않습니다.

## 리포트

문제가 생기면 다음 파일을 먼저 확인합니다.

- `scripts/reports/notion_sync_report.md`: 단계별 성공과 실패, Sync Key, 오류, 미해결 링크
- `scripts/reports/notion_orphan_cleanup_plan.md`: 정본 페이지, 중복과 orphan 후보, 차단 이유
- `scripts/reports/cloudinary_cleanup_report.md`: 사용 중 이미지와 미사용 후보

권장 복구 순서:

1. `notion_sync_report.md`에서 첫 실패 원인을 확인합니다.
2. 인증정보, 데이터베이스 속성, 네트워크 또는 로컬 파일 문제를 수정합니다.
3. `scripts/run_notion_sync.bat --skip-orphan-cleanup`으로 다시 실행합니다.
4. 실패와 미해결 링크가 0인지 확인합니다.
5. 트레이의 `외부 서비스 > Notion > 전체 동기화`를 한 번 더 실행해 필요한 cleanup을 수행합니다.

## 오류별 확인 사항

- `401`, `403`: `NOTION_TOKEN`, 데이터베이스 ID와 integration 연결 권한 확인
- `400` 속성 오류: `Sync Key`가 `rich_text`인지 확인
- `429`: 잠시 기다린 뒤 재실행하고 API 사용 제한 확인
- `5xx`, 타임아웃: Notion 서비스와 네트워크 확인 후 재실행
- `Local image file was not found`: 첨부파일 위치와 실제 파일명 확인
- Cloudinary 업로드 실패: cloud name, upload preset과 이미지 파일 확인
- `[BUSY]`: 다른 로컬 분류나 동기화가 끝난 뒤 재실행
- 상태 JSON 손상: 파일을 삭제하지 말고 먼저 복사해 보관한 뒤 복구 여부 결정

## 코드 구조

Notion 코드는 로컬 분류기와 분리되어 있습니다.

- `scripts/sync_to_notion.py`: CLI, 설정과 전체 실행 순서
- `scripts/notion_api.py`: HTTP 요청, 재시도, 페이지와 블록 작업
- `scripts/notion_render.py`: Markdown과 Notion 블록 변환
- `scripts/notion_state.py`: Sync Key 상태, 해시, checkpoint와 report
- `scripts/sync_cleanup.py`: 정본 선택, orphan 보호와 Cloudinary 후처리
- `scripts/sync_contracts.py`: 공용 속성명과 Sync Key 정규화
- `scripts/cloudinary_cleanup.py`: 이미지 사용 여부와 삭제 수명주기

API 변경은 `notion_api.py`, 표시 형식은 `notion_render.py`, 상태 형식은 `notion_state.py`, 정리 정책은 `sync_cleanup.py`에서 다룹니다.
