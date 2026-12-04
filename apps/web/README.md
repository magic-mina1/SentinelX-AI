# SentinelX Frontend

    npm install
    npm run dev

Open http://localhost:3000 — any email/password works (demo login).

## Language (AR / EN)
- Toggle button is in the header (and on the login page).
- Source text in the code is Arabic; English lives in `src/i18n/en.js`.
- To add/change a translation: add `"<arabic text>": "<english text>"` there.
- In components use: `const { t } = useLanguage();` then `t('نص عربي')`.
