name: อัปเดตข้อมูลกองทุน
on:
  schedule:
    - cron: "30 14 * * 1-5"   # 21:30 น. เวลาไทย วันจันทร์-ศุกร์
  workflow_dispatch: {}
permissions:
  contents: write
jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - name: ดึงข้อมูลจาก ก.ล.ต.
        env:
          SEC_KEY: ${{ secrets.SEC_KEY }}
          RISK_PATH: ${{ vars.RISK_PATH }}
          SPEC_PATH: ${{ vars.SPEC_PATH }}
          ALLOC_PATH: ${{ vars.ALLOC_PATH }}
          TOP_PATH: ${{ vars.TOP_PATH }}
        run: python scripts/fetch_fund.py
      - name: บันทึกผล
        run: |
          git config user.name "fund-data-bot"
          git config user.email "actions@users.noreply.github.com"
          git add fund-data.json nav
          git diff --cached --quiet || (git commit -m "อัปเดตข้อมูลกองทุน" && git push)
