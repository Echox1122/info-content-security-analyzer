export default async ({ slidep, fs }) => {
  const deck = await slidep.open('观澜演示.pptx');
  for (const name of ['02.slide', '03.slide', '04.slide', '05.slide', '06.slide', '07.slide', '08.slide', '09.slide', '10.slide']) {
    const { pageIndex, slideCount } = await deck.page.append({
      dslFile: 'slides/' + name,
    });
    const receipt = JSON.stringify({ source: name, pageIndex, slideCount });
    fs.appendFileSync('write-progress.jsonl', receipt + '\n');
    console.log(receipt);
  }
};
