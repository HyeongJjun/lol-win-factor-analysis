# src/

분석·전처리·모델링에서 반복해서 쓰는 파이썬 모듈을 여기 둡니다. (노트북에 코드를 복붙하지 않고 import해서 재사용)

예시 구성:
- preprocessing.py  — 결측치 처리, cs 파생, kda 파생 등 공통 전처리 함수
- eda.py            — Cohen's d 계산, 그룹별 비교 유틸
- train.py          — 모델 학습/평가 파이프라인
- predict.py        — 저장된 모델로 추론하는 함수 (app/에서 import해서 씀)
