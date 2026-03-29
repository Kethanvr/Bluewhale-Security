const fs = require('fs');

const path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/service.py';
let code = fs.readFileSync(path, 'utf8');

// I will insert a logger into `config(self)` in service.py

const target1 = `    @property
    def config(self) -> LLMConfig:`;

const replace1 = `    @property
    def config(self) -> LLMConfig:
        if self._config is None:
            config = self._init_config()
            logger.info("================ LLM CONFIGURATION STAGE ================")
            logger.info(f"➜ Engine: {config.provider.value.upper()}")
            logger.info(f"➜ Target Model: {config.model}")
            if config.base_url: logger.info(f"➜ Custom Base URL: {config.base_url}")
            logger.info("=========================================================")
            
        return self._config

    def __old_config_stub(self) -> LLMConfig:`;

code = code.replace(target1, replace1);

// Inside `analyze_code_with_rules` let's log the steps
const target2 = `    async def analyze_code_with_rules(`;
const replace2 = `    async def analyze_code_with_rules(`;

fs.writeFileSync(path, code);
