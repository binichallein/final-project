# 前端接口契约（给 C 的交接件）

本目录**不是**第三阶段的前端成品，只是第二阶段交接时给 C 的契约说明与最小联调页。
正式页面、查询表单、结果表格与图表由 C 在第三阶段实现。

- 接口清单与字段：`../backend/docs/API接口文档.md`
- 联调替身：`python3 ../backend/scripts/mock_server.py --port 8001`
- 最小联调页：直接用浏览器打开 `demo.html`，把页面顶部 `BASE_URL` 改为后端地址即可
- 强约束：前端只发 HTTP 请求，**不引入 pymysql、不配置数据库账号、不直接连接 MySQL**
