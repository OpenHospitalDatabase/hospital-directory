# Data releases

每个正式数据版本使用独立目录：

```text
releases/
└── 2026.08.0/
    ├── hospitals.jsonl
    ├── hospitals.csv
    ├── manifest.json
    ├── checksums.txt
    └── CHANGELOG.md
```

`manifest.json` 至少记录数据版本、Schema 版本、生成时间、记录数、来源覆盖、许可证和生成代码的 Git commit。
