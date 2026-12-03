"use strict";

// Source: https://www.supremecourt.gov/about/members_text.aspx
// Each seat stores display name, role, oath date, end of service and roster spelling.
// Presidency years: https://guides.loc.gov/presidents-portraits/chronological
const presidents = [
    {"name":"Donald Trump","number":"45 & 47","term":"2017–2021, 2025–present","seats":[["Neil M. Gorsuch","Associate Justice","April 10, 2017","present","Gorsuch, Neil M."],["Brett M. Kavanaugh","Associate Justice","October 6, 2018","present","Kavanaugh, Brett M."],["Amy Coney Barrett","Associate Justice","October 27, 2020","present","Barrett, Amy Coney"]]},
    {"name":"Joe Biden","number":"46","term":"2021–2025","seats":[["Ketanji Brown Jackson","Associate Justice","June 30, 2022","present","Jackson, Ketanji Brown"]]},
    {"name":"Barack Obama","number":"44","term":"2009–2017","seats":[["Sonia Sotomayor","Associate Justice","August 8, 2009","present","Sotomayor, Sonia"],["Elena Kagan","Associate Justice","August 7, 2010","present","Kagan, Elena"]]},
    {"name":"George W. Bush","number":"43","term":"2001–2009","seats":[["John G. Roberts, Jr.","Chief Justice","September 29, 2005","present","Roberts, John G., Jr."],["Samuel A. Alito, Jr.","Associate Justice","January 31, 2006","present","Alito, Samuel A., Jr."]]},
    {"name":"Bill Clinton","number":"42","term":"1993–2001","seats":[["Ruth Bader Ginsburg","Associate Justice","August 10, 1993","September 18, 2020","Ginsburg, Ruth Bader"],["Stephen G. Breyer","Associate Justice","August 3, 1994","June 30, 2022","Breyer, Stephen G."]]},
    {"name":"George H. W. Bush","number":"41","term":"1989–1993","seats":[["David H. Souter","Associate Justice","October 9, 1990","June 29, 2009","Souter, David H."],["Clarence Thomas","Associate Justice","October 23, 1991","present","Thomas, Clarence"]]},
    {"name":"Ronald Reagan","number":"40","term":"1981–1989","seats":[["Sandra Day O'Connor","Associate Justice","September 25, 1981","January 31, 2006","O'Connor, Sandra Day"],["William H. Rehnquist","Chief Justice","September 26, 1986","September 3, 2005","Rehnquist, William H."],["Antonin Scalia","Associate Justice","September 26, 1986","February 13, 2016","Scalia, Antonin"],["Anthony M. Kennedy","Associate Justice","February 18, 1988","July 31, 2018","Kennedy, Anthony M."]]},
    {"name":"Jimmy Carter","number":"39","term":"1977–1981","seats":[]},
    {"name":"Gerald Ford","number":"38","term":"1974–1977","seats":[["John Paul Stevens","Associate Justice","December 19, 1975","June 29, 2010","Stevens, John Paul"]]},
    {"name":"Richard Nixon","number":"37","term":"1969–1974","seats":[["Warren Earl Burger","Chief Justice","June 23, 1969","September 26, 1986","Burger, Warren Earl"],["Harry A. Blackmun","Associate Justice","June 9, 1970","August 3, 1994","Blackmun, Harry A."],["Lewis F. Powell, Jr.","Associate Justice","January 7, 1972","June 26, 1987","Powell, Lewis F., Jr."],["William H. Rehnquist","Associate Justice","January 7, 1972","September 26, 1986","Rehnquist, William H."]]},
    {"name":"Lyndon B. Johnson","number":"36","term":"1963–1969","seats":[["Abe Fortas","Associate Justice","October 4, 1965","May 14, 1969","Fortas, Abe"],["Thurgood Marshall","Associate Justice","October 2, 1967","October 1, 1991","Marshall, Thurgood"]]},
    {"name":"John F. Kennedy","number":"35","term":"1961–1963","seats":[["Byron Raymond White","Associate Justice","April 16, 1962","June 28, 1993","White, Byron Raymond"],["Arthur Joseph Goldberg","Associate Justice","October 1, 1962","July 25, 1965","Goldberg, Arthur Joseph"]]},
    {"name":"Dwight D. Eisenhower","number":"34","term":"1953–1961","seats":[["Earl Warren","Chief Justice","October 5, 1953","June 23, 1969","Warren, Earl"],["John Marshall Harlan","Associate Justice","March 28, 1955","September 23, 1971","Harlan, John Marshall"],["William J. Brennan, Jr.","Associate Justice","October 16, 1956","July 20, 1990","Brennan, William J., Jr."],["Charles Evans Whittaker","Associate Justice","March 25, 1957","March 31, 1962","Whittaker, Charles Evans"],["Potter Stewart","Associate Justice","October 14, 1958","July 3, 1981","Stewart, Potter"]]},
    {"name":"Harry S. Truman","number":"33","term":"1945–1953","seats":[["Harold Hitz Burton","Associate Justice","October 1, 1945","October 13, 1958","Burton, Harold Hitz"],["Fred Moore Vinson","Chief Justice","June 24, 1946","September 8, 1953","Vinson, Fred Moore"],["Tom Campbell Clark","Associate Justice","August 24, 1949","June 12, 1967","Clark, Tom Campbell"],["Sherman Minton","Associate Justice","October 12, 1949","October 15, 1956","Minton, Sherman"]]},
    {"name":"Franklin D. Roosevelt","number":"32","term":"1933–1945","seats":[["Hugo Lafayette Black","Associate Justice","August 19, 1937","September 17, 1971","Black, Hugo Lafayette"],["Stanley Forman Reed","Associate Justice","January 31, 1938","February 25, 1957","Reed, Stanley Forman"],["Felix Frankfurter","Associate Justice","January 30, 1939","August 28, 1962","Frankfurter, Felix"],["William Orville Douglas","Associate Justice","April 17, 1939","November 12, 1975","Douglas, William Orville"],["Frank Murphy","Associate Justice","February 5, 1940","July 19, 1949","Murphy, Frank"],["Harlan Fiske Stone","Chief Justice","July 3, 1941","April 22, 1946","Stone, Harlan Fiske"],["James Francis Byrnes","Associate Justice","July 8, 1941","October 3, 1942","Byrnes, James Francis"],["Robert Houghwout Jackson","Associate Justice","July 11, 1941","October 9, 1954","Jackson, Robert Houghwout"],["Wiley Blount Rutledge","Associate Justice","February 15, 1943","September 10, 1949","Rutledge, Wiley Blount"]]},
    {"name":"Herbert Hoover","number":"31","term":"1929–1933","seats":[["Charles Evans Hughes","Chief Justice","February 24, 1930","June 30, 1941","Hughes, Charles Evans"],["Owen Josephus Roberts","Associate Justice","June 2, 1930","July 31, 1945","Roberts, Owen Josephus"],["Benjamin Nathan Cardozo","Associate Justice","March 14, 1932","July 9, 1938","Cardozo, Benjamin Nathan"]]},
    {"name":"Calvin Coolidge","number":"30","term":"1923–1929","seats":[["Harlan Fiske Stone","Associate Justice","March 2, 1925","July 2, 1941","Stone, Harlan Fiske"]]},
    {"name":"Warren G. Harding","number":"29","term":"1921–1923","seats":[["William Howard Taft","Chief Justice","July 11, 1921","February 3, 1930","Taft, William Howard"],["George Sutherland","Associate Justice","October 2, 1922","January 17, 1938","Sutherland, George"],["Pierce Butler","Associate Justice","January 2, 1923","November 16, 1939","Butler, Pierce"],["Edward Terry Sanford","Associate Justice","February 19, 1923","March 8, 1930","Sanford, Edward Terry"]]},
    {"name":"Woodrow Wilson","number":"28","term":"1913–1921","seats":[["James Clark McReynolds","Associate Justice","October 12, 1914","January 31, 1941","McReynolds, James Clark"],["Louis Dembitz Brandeis","Associate Justice","June 5, 1916","February 13, 1939","Brandeis, Louis Dembitz"],["John Hessin Clarke","Associate Justice","October 9, 1916","September 18, 1922","Clarke, John Hessin"]]},
    {"name":"William Howard Taft","number":"27","term":"1909–1913","seats":[["Horace Harmon Lurton","Associate Justice","January 3, 1910","July 12, 1914","Lurton, Horace Harmon"],["Charles Evans Hughes","Associate Justice","October 10, 1910","June 10, 1916","Hughes, Charles Evans"],["Edward Douglass White","Chief Justice","December 19, 1910","May 19, 1921","White, Edward Douglass"],["Willis Van Devanter","Associate Justice","January 3, 1911","June 2, 1937","Van Devanter, Willis"],["Joseph Rucker Lamar","Associate Justice","January 3, 1911","January 2, 1916","Lamar, Joseph Rucker"],["Mahlon Pitney","Associate Justice","March 18, 1912","December 31, 1922","Pitney, Mahlon"]]},
    {"name":"Theodore Roosevelt","number":"26","term":"1901–1909","seats":[["Oliver Wendell Holmes","Associate Justice","December 8, 1902","January 12, 1932","Holmes, Oliver Wendell"],["William Rufus Day","Associate Justice","March 2, 1903","November 13, 1922","Day, William Rufus"],["William Henry Moody","Associate Justice","December 17, 1906","November 20, 1910","Moody, William Henry"]]},
    {"name":"William McKinley","number":"25","term":"1897–1901","seats":[["Joseph McKenna","Associate Justice","January 26, 1898","January 5, 1925","McKenna, Joseph"]]},
    {"name":"Benjamin Harrison","number":"23","term":"1889–1893","seats":[["David Josiah Brewer","Associate Justice","January 6, 1890","March 28, 1910","Brewer, David Josiah"],["Henry Billings Brown","Associate Justice","January 5, 1891","May 28, 1906","Brown, Henry Billings"],["George Shiras, Jr.","Associate Justice","October 10, 1892","February 23, 1903","Shiras, George, Jr."],["Howell Edmunds Jackson","Associate Justice","March 4, 1893","August 8, 1895","Jackson, Howell Edmunds"]]},
    {"name":"Grover Cleveland","number":"22 & 24","term":"1885–1889, 1893–1897","seats":[["Lucius Quintus C. Lamar","Associate Justice","January 18, 1888","January 23, 1893","Lamar, Lucius Quintus C."],["Melville Weston Fuller","Chief Justice","October 8, 1888","July 4, 1910","Fuller, Melville Weston"],["Edward Douglass White","Associate Justice","March 12, 1894","December 18, 1910","White, Edward Douglass"],["Rufus Wheeler Peckham","Associate Justice","January 6, 1896","October 24, 1909","Peckham, Rufus Wheeler"]]},
    {"name":"Chester A. Arthur","number":"21","term":"1881–1885","seats":[["Horace Gray","Associate Justice","January 9, 1882","September 15, 1902","Gray, Horace"],["Samuel Blatchford","Associate Justice","April 3, 1882","July 7, 1893","Blatchford, Samuel"]]},
    {"name":"James A. Garfield","number":"20","term":"1881","seats":[["Stanley Matthews","Associate Justice","May 17, 1881","March 22, 1889","Matthews, Stanley"]]},
    {"name":"Rutherford B. Hayes","number":"19","term":"1877–1881","seats":[["John Marshall Harlan","Associate Justice","December 10, 1877","October 14, 1911","Harlan, John Marshall"],["William Burnham Woods","Associate Justice","January 5, 1881","May 14, 1887","Woods, William Burnham"]]},
    {"name":"Ulysses S. Grant","number":"18","term":"1869–1877","seats":[["William Strong","Associate Justice","March 14, 1870","December 14, 1880","Strong, William"],["Joseph P. Bradley","Associate Justice","March 23, 1870","January 22, 1892","Bradley, Joseph P."],["Ward Hunt","Associate Justice","January 9, 1873","January 27, 1882","Hunt, Ward"],["Morrison Remick Waite","Chief Justice","March 4, 1874","March 23, 1888","Waite, Morrison Remick"]]},
    {"name":"Andrew Johnson","number":"17","term":"1865–1869","seats":[]},
    {"name":"Abraham Lincoln","number":"16","term":"1861–1865","seats":[["Noah Haynes Swayne","Associate Justice","January 27, 1862","January 24, 1881","Swayne, Noah Haynes"],["Samuel Freeman Miller","Associate Justice","July 21, 1862","October 13, 1890","Miller, Samuel Freeman"],["David Davis","Associate Justice","December 10, 1862","March 4, 1877","Davis, David"],["Stephen Johnson Field","Associate Justice","May 20, 1863","December 1, 1897","Field, Stephen Johnson"],["Salmon Portland Chase","Chief Justice","December 15, 1864","May 7, 1873","Chase, Salmon Portland"]]},
    {"name":"James Buchanan","number":"15","term":"1857–1861","seats":[["Nathan Clifford","Associate Justice","January 21, 1858","July 25, 1881","Clifford, Nathan"]]},
    {"name":"Franklin Pierce","number":"14","term":"1853–1857","seats":[["John Archibald Campbell","Associate Justice","April 11, 1853 †","April 30, 1861","Campbell, John Archibald"]]},
    {"name":"Millard Fillmore","number":"13","term":"1850–1853","seats":[["Benjamin Robbins Curtis","Associate Justice","October 10, 1851","September 30, 1857","Curtis, Benjamin Robbins"]]},
    {"name":"Zachary Taylor","number":"12","term":"1849–1850","seats":[]},
    {"name":"James K. Polk","number":"11","term":"1845–1849","seats":[["Levi Woodbury","Associate Justice","September 23, 1845","September 4, 1851","Woodbury, Levi"],["Robert Cooper Grier","Associate Justice","August 10, 1846","January 31, 1870","Grier, Robert Cooper"]]},
    {"name":"John Tyler","number":"10","term":"1841–1845","seats":[["Samuel Nelson","Associate Justice","February 27, 1845","November 28, 1872","Nelson, Samuel"]]},
    {"name":"William Henry Harrison","number":"9","term":"1841","seats":[]},
    {"name":"Martin Van Buren","number":"8","term":"1837–1841","seats":[["John McKinley","Associate Justice","January 9, 1838 †","July 19, 1852","McKinley, John"],["Peter Vivian Daniel","Associate Justice","January 10, 1842 †","May 31, 1860","Daniel, Peter Vivian"]]},
    {"name":"Andrew Jackson","number":"7","term":"1829–1837","seats":[["John McLean","Associate Justice","March 12, 1829","April 4, 1861","McLean, John"],["Henry Baldwin","Associate Justice","January 18, 1830","April 21, 1844","Baldwin, Henry"],["James Moore Wayne","Associate Justice","January 14, 1835","July 5, 1867","Wayne, James Moore"],["Roger Brooke Taney","Chief Justice","March 28, 1836","October 12, 1864","Taney, Roger Brooke"],["Philip Pendleton Barbour","Associate Justice","May 12, 1836","February 25, 1841","Barbour, Philip Pendleton"],["John Catron","Associate Justice","May 1, 1837","May 30, 1865","Catron, John"]]},
    {"name":"John Quincy Adams","number":"6","term":"1825–1829","seats":[["Robert Trimble","Associate Justice","June 16, 1826","August 25, 1828","Trimble, Robert"]]},
    {"name":"James Monroe","number":"5","term":"1817–1825","seats":[["Smith Thompson","Associate Justice","September 1, 1823","December 18, 1843","Thompson, Smith"]]},
    {"name":"James Madison","number":"4","term":"1809–1817","seats":[["Gabriel Duvall","Associate Justice","November 23, 1811","January 14, 1835","Duvall, Gabriel"],["Joseph Story","Associate Justice","February 3, 1812 †","September 10, 1845","Story, Joseph"]]},
    {"name":"Thomas Jefferson","number":"3","term":"1801–1809","seats":[["William Johnson","Associate Justice","May 7, 1804","August 4, 1834","Johnson, William"],["Brockholst Livingston","Associate Justice","January 20, 1807","March 18, 1823","Livingston, Brockholst"],["Thomas Todd","Associate Justice","May 4, 1807","February 7, 1826","Todd, Thomas"]]},
    {"name":"John Adams","number":"2","term":"1797–1801","seats":[["Bushrod Washington","Associate Justice","November 9, 1798","November 26, 1829","Washington, Bushrod"],["Alfred Moore","Associate Justice","April 21, 1800","January 26, 1804","Moore, Alfred"],["John Marshall","Chief Justice","February 4, 1801","July 6, 1835","Marshall, John"]]},
    {"name":"George Washington","number":"1","term":"1789–1797","seats":[["James Wilson","Associate Justice","October 5, 1789","August 21, 1798","Wilson, James"],["John Jay","Chief Justice","October 19, 1789","June 29, 1795","Jay, John"],["William Cushing","Associate Justice","February 2, 1790 †","September 13, 1810","Cushing, William"],["John Blair","Associate Justice","February 2, 1790 †","October 25, 1795","Blair, John"],["John Rutledge","Associate Justice","February 15, 1790","March 5, 1791","Rutledge, John"],["James Iredell","Associate Justice","May 12, 1790","October 20, 1799","Iredell, James"],["Thomas Johnson","Associate Justice","September 19, 1791","January 16, 1793","Johnson, Thomas"],["William Paterson","Associate Justice","March 11, 1793","September 9, 1806","Paterson, William"],["John Rutledge","Chief Justice","August 12, 1795","December 15, 1795","Rutledge, John"],["Samuel Chase","Associate Justice","February 4, 1796","June 19, 1811","Chase, Samuel"],["Oliver Ellsworth","Chief Justice","March 8, 1796","December 15, 1800","Ellsworth, Oliver"]]}
];

const find = id => document.getElementById(id);
const search = find("q");
const order = find("sort");
const list = find("list");
const expand = find("expand");
const params = new URLSearchParams(location.search);
const max = Math.max(...presidents.map(p => p.seats.length));
const clean = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
const node = (tag, value) => {
    const el = document.createElement(tag);
    el.textContent = value;
    return el;
};

function makeRow(p) {
    const row = document.createElement("details");
    const heading = document.createElement("summary");
    const label = node("span", p.name);
    label.append(node("small", p.term));
    const bar = document.createElement("meter");
    bar.max = max;
    bar.value = p.seats.length;
    bar.setAttribute("aria-hidden", "true");
    const count = node("span", p.seats.length + (p.seats.length === 1 ? " appointment" : " appointments"));
    heading.append(node("small", p.number), label, bar, count);
    row.append(heading);
    const appointments = document.createElement("ul");
    for (const [name, role, start, end, roster] of p.seats) {
        const item = document.createElement("li");
        const link = node("a", name);
        link.href = "https://www.supremecourt.gov/about/members_text.aspx#:~:text=" + encodeURIComponent(roster);
        link.title = "View the Supreme Court roster";
        item.append(link, node("span", role), node("span", start + " – " + end));
        appointments.append(item);
    }
    if (p.seats.length) row.append(appointments);
    else row.append(node("p", "No Supreme Court appointee took office under this president."));
    return row;
}

function updateToggle() {
    expand.textContent = list.querySelector("details:not([open])") ? "Expand all" : "Collapse all";
}

function render() {
    const query = clean(search.value);
    const matches = presidents.filter(p => clean(p.name).includes(query)
        || p.seats.some(([name, , , , roster]) => clean(name).includes(query) || clean(roster).includes(query)));
    if (order.value === "first") matches.sort((a, b) => parseInt(a.number) - parseInt(b.number));
    if (order.value === "most") matches.sort((a, b) => b.seats.length - a.seats.length);
    const total = matches.reduce((n, p) => n + p.seats.length, 0);
    find("total").textContent = matches.length
        ? matches.length + (matches.length === 1 ? " president" : " presidents") + " · " + total
            + (total === 1 ? " appointment" : " appointments") + (query ? " across matching presidencies" : "")
        : "No matching presidents or justices.";
    expand.hidden = !matches.length;
    find("reset").hidden = !!matches.length;
    list.replaceChildren(...matches.map((p, i) => {
        const row = makeRow(p);
        row.open = i === 0 || Boolean(query);
        return row;
    }));
    updateToggle();
    const state = new URLSearchParams();
    if (search.value) state.set("q", search.value);
    if (order.value !== "recent") state.set("sort", order.value);
    history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
}

search.value = params.get("q") || "";
if (["first", "most"].includes(params.get("sort"))) order.value = params.get("sort");
search.addEventListener("input", render);
order.addEventListener("change", render);
list.addEventListener("toggle", updateToggle, true);
expand.addEventListener("click", () => {
    const open = !!list.querySelector("details:not([open])");
    for (const row of list.children) row.open = open;
    updateToggle();
});
find("reset").addEventListener("click", () => { search.value = ""; render(); search.focus(); });
render();
