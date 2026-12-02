import {defineConfig} from "@playwright/test";
export default defineConfig({
  testDir:"./tests",
  workers:1,
  use:{baseURL:"http://localhost:3000",launchOptions:process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{}},
});
