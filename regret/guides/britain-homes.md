# Britain: buying or renting a home

- Prices are for the whole home, so use area_m2 = 1. Open this page for any city and month:
  https://landregistry.data.gov.uk/data/ukhpi/region/manchester/month/2018-06.json (averagePriceFlatMaisonette,
  averagePriceTerraced, averagePriceFirstTimeBuyer and so on). The newest months may be missing.
- The mortgage rate is fixed only for some years, usually 2 or 5. Then a new rate comes. It is often much higher than
  the first one, and it changes the answer. Use refinance = false: the new rate comes by itself.
- Mortgage rates by month since 2018, from the Bank of England. IUMBV34 is 2 years fixed with a 25% deposit,
  IUMB482 is 2 years fixed with a 10% deposit, IUMBV42 is 5 years fixed with a 25% deposit:
  https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2018&Dateto=01/Dec/2026&SeriesCodes=IUMBV34,IUMBV42,IUMB482&CSVF=TT&UsingCodes=Y&VPD=Y&VFD=N
  Save the rate for the purchase month and for every month when the fixed years end.
- buying_costs: stamp duty by the rules of the purchase month (it changed in 2020, 2021, 2022 and 2025, and
  first-time buyers often pay less) plus about 2,000 pounds for the lawyer and the survey.
- Owners of flats pay a service charge. Search for the Hamptons service charge index. It gives yearly numbers by region,
  so divide by 12 and save several years, because it grows fast. Houses usually have none: use an empty fees_facts.
- repairs_facts: work inside the home, insurance and small ground rent. For a flat a guess of 25-125 pounds a month is
  fine. A house costs more, because the owner also pays for the roof and the walls.
