import fs from 'node:fs/promises';
import {FileBlob, SpreadsheetFile} from '@oai/artifact-tool';
const wb = await SpreadsheetFile.importXlsx(await FileBlob.load('Plan.xlsx'));
console.log((await wb.inspect({kind:'sheet,drawing',maxChars:5000})).ndjson);
const img = await wb.render({sheetName:'Sheet1',range:'F7:W47',scale:1.5,format:'png'});
await fs.writeFile('tmp/pdfs/workbook_orientation.png',new Uint8Array(await img.arrayBuffer()));
