# Безопасность

Если вы нашли уязвимость в API Qaida (`api.qaida.io`), сайте `qaida.io` или в этом репозитории, напишите на **qaida@tenzor-ai.com**. Опишите, что нашли и как это повторить. Не публикуйте подробности в issue, пока мы не ответили.

Если ключ API попал в публичное место (в issue, в коммит, на страницу), сообщите на тот же адрес: ключ перевыпустят. В примерах и рецептах этого репозитория ключ читается из переменной окружения `QAIDA_API_KEY` и в код не вписывается; вызывайте API со своего сервера, а не со страницы в браузере.

Ошибки в примерах и неверные ответы для адресов — это не уязвимости, для них есть [шаблон обращения](.github/ISSUE_TEMPLATE/example-error.yml).

---

# Security

To report a vulnerability in the Qaida API (`api.qaida.io`), the `qaida.io` site or this repository, write to **qaida@tenzor-ai.com** with what you found and how to reproduce it. Please do not publish details in an issue before we have replied.

If an API key has leaked (into an issue, a commit, a web page), tell us at the same address and the key will be reissued. The examples and recipes here read the key from the `QAIDA_API_KEY` environment variable and never hard-code it; call the API from your own server, not from a browser page.

Mistakes in examples and wrong answers for an address are not vulnerabilities: use the [issue template](.github/ISSUE_TEMPLATE/example-error.yml).
