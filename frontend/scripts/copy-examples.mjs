// Mock mode and fixtures read the contract examples; copying them keeps the app inside its own folder
// so the static export never depends on files outside frontend/.
import { copyFile } from "node:fs/promises";

await copyFile(new URL("../../contracts/examples.json", import.meta.url), new URL("../src/lib/api/examples.json", import.meta.url));
console.log("copied contracts/examples.json to src/lib/api/examples.json");
