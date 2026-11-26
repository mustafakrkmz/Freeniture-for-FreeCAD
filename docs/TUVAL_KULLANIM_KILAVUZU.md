# Freeniture Tuvali — Kullanım Kılavuzu

Tuval, şablona bağlı kalmadan mobilya tasarlamanın yoludur. Bir kutu çizersiniz, onu çizgilerle bölgelere ayırırsınız,
her bölgeye bir iş verirsiniz (raf, kapak, çekmece, açık). Freeniture bütün levhaları, delikleri ve listeleri kendisi
çıkarır. Bir ölçüyü değiştirdiğinizde tasarımın mantığı korunur: eşit bölmeler eşit kalır, sabit tuttuğunuz genişlik
değişmez.

---

## 1. Önce dört kavram

| Kavram | Ne demek | Örnek |
|---|---|---|
| **Sınır** | Mobilyanın dış kutusu: genişlik × yükseklik × derinlik, önden bakılır. | 1800 × 600 × 450 TV ünitesi |
| **Bölge** (S1, S2…) | Sınırın içindeki boş alan. Henüz levha değildir. İlk bölge S1, sınırın kendisidir. | TV ünitesinin sol bölmesi |
| **Çizgi** (D1, D2…) | Bir bölgeyi ikiye ayıran dikey ya da yatay çizgi. Ya **ortak panel** (tek levha) ya **referans çizgisi** (levha yok, sadece ayrım) olur. | İki bölmeyi ayıran dikme |
| **İşlev** | Bir bölgenin içine ne konduğu: **Raflar ve kapaklar** (ikisi de 0 ise açık niş) ya da **Çekmeceler**. Birden çok bölgeye **ortak kapak** da verilebilir. | Sol bölmeye 2 kapak |

Önemli noktalar:

- **Kimlikler kalıcıdır.** Bir bölgeyi böldüğünüzde iki yeni bölge (örneğin S2, S3) ve bir çizgi (D1) doğar. Birleştirince
  bu kimlikler emekliye ayrılır ve bir daha kullanılmaz.
- **Levhalar gerçek "bağlı parça"dır.** Kesim listesine, etiketlere, delik planına, CNC'ye, maliyete aynı yoldan girer.

---

## 2. Tuvali açmak

1. Freeniture panelinde (FreeCAD'in solundaki panel) en üstteki **Mobilya türü**'nde **Levha mobilya**'nın altında
   **Tuval**'i seçin.
2. Proje yoksa önce **Yeni proje**'ye basın.
3. Panelin altında tuval sayfası açılır. Sayfa uzunsa fare tekerleğiyle ya da sağdaki kaydırma çubuğuyla aşağı inin.

Sayfanın düzeni yukarıdan aşağıya:

```
[ Tuval listesi ▾ ] [＋ Yeni tuval] [Kopyala] [Sil]
 (Yeni tuval kutusu)
 ┌──────────────────────────────┐
 │   ÖN GÖRÜNÜŞ ÇİZİMİ          │  ← tıklayın, it / çek (Ctrl: kopya; Shift, Ctrl+Shift ile de)
 └──────────────────────────────┘
 Fare kısayolları (tek satır hatırlatma)
 ☐ İlişkileri göster
☑ Her levhanın ölçüsünü göster
 (Yalnız seçtiğiniz şeyin grupları)
 Durum satırı (✓ ya da ⚠ ve nedeni)
```

Altta her zaman **yalnız seçtiğiniz şeyle yapılabilenler** görünür, hep aynı numaralı gruplarla:

| Grup | İçinde | Ne zaman görünür |
|---|---|---|
| **1. Başlangıç** | Yeni tuval (ad, şablon, ölçü, kenar panelleri), ölçüyü değiştirme, şablon olarak saklama | Yeni tuvalde; hiçbir şey seçili değilken |
| **2. Geometri** | Bölme, eşit bölme, çizginin türü, birleştirme, sınırın panelleri, baza, üst kontur, paneli kaldırma | Bölge, çizgi, panel ya da hiçbir şey seçiliyken |
| **3. İç donanım** | Raflar ve kapaklar / çekmeceler, ortak kapak, bölgenin kendi panelleri (arkalık dahil), kapak ayarları | Bölge seçiliyken; kapak ayarları hiçbir şey seçili değilken |
| **4.** (sayfaya göre adı değişir) | Bölgede **Derinlik ve en az ölçü**; çizgide **Yeri ve hizası** (konum kuralı, değeri, hizalama ve birleştirme); levhada **Hizalı ve birleşik levhalar**. Her birinin başında ne işe yaradığı yazar. | Çizgi, bölge ya da levha seçiliyken (bölgede kapalı gelir) |
| **5. Parça işlemleri** | Malzeme, kenar bandı, delik, kanal, bağlantı — Bağlı Parça sayfasında açılır | Panel ya da ortak panel seçiliyken |
| **6. Üretim** | Parçaları denetle, Çizimler ve listeler, Kesim listesi CSV, CNC dosyaları | Hiçbir şey seçili değilken |

Boş bir yere tıklayınca seçim kalkar ve mobilyanın bütünüyle ilgili gruplar gelir. Kapalı bir grubun başlığına
tıklayınca açılır; kapalıyken başlığında özeti yazar (örneğin `1800 × 600 × 450 mm`).

---

## 3. İlk tasarım: adım adım bir TV ünitesi

**Hedef:** 1800 × 600 × 450 mm, üç eşit bölme. Sol ve sağ bölme kapaklı, ortası açık raflı.

### Adım 1 — Sınırı çizin
1. **＋ Yeni tuval**'e basın (ilk tuvalde kutu zaten açıktır). **Kopyala** seçili tuvalin yanına aynı tasarımı ve aynı ayarlı levhaları (malzeme, bant, bağlantılar) koyar.
2. **Ad:** `TV ünitesi`.
3. **Başlangıç:** `Boş sınır` kalsın.
4. **Genişlik** 1800, **Yükseklik** 600, **Derinlik** 450 yazın.
5. **Kenarlarındaki paneller:** Sol, Sağ, Alt, Üst işaretli kalsın. Arkalık istiyorsanız Arka'yı da işaretleyin.
6. **Panel kalınlığı:** 18.
7. **Sınırı oluştur**'a basın.

Çizimde bir dikdörtgen ve içinde **S1** görünür. 3B görünüşte dört levha oluşmuştur.

### Adım 2 — Üç eşit bölmeye ayırın
1. Çizimde **S1**'in içine tıklayın. Altta bölge kontrolleri açılır.
2. **Çizgi ortak panel olsun** işaretli kalsın, kalınlık 18.
3. **Böl** kutusuna `3` yazın, **yan yana**'ya basın.

İki dikme (D1, D2) gelir; üç bölmenin net genişlikleri eşittir. Bölmeler soldan sağa **S2, S4, S5**'tir. Çizimdeki
etiketlere bakın.

### Adım 3 — Bölgelere iş verin
1. Sol bölmeye (**S2**) tıklayın ▸ **Raflar ve kapaklar** ▸ Raflar `1`, Kapaklar `1`, **Soldan menteşeli** ▸
   **Uygula**.
2. Orta bölmeye (**S4**) tıklayın ▸ Raflar `1`, Kapaklar `0` ▸ **Uygula**.
3. Sağ bölmeye (**S5**) tıklayın ▸ Kapaklar `1`, **Sağdan menteşeli** ▸ **Uygula**.

Çizimde kapaklar yarı saydam mor görünür. Açılış çizgilerinin birleştiği taraf menteşe tarafıdır.

Hepsi bu. Kapaklar, menteşe delikleri, kulp delikleri, raflar ve donanım listesi hazırdır.

### Adım 4 — Ölçüyü değiştirin, mantık korunur
En kolayı fareyle: **Shift**'e basılı tutun, çizimde sınırın **sağ kenarını** tutup sağa sürükleyin. Sol üstte yeni
genişlik yazar (`Genişlik 2400 mm`); bırakınca tek adımda uygulanır. Shift ilişkilere göre esnetir (eşit bölmeler eşit
kalır). Shift'siz sürüklerseniz **it / çek** olur: yalnız sağdaki bölme genişler (bkz. bölüm 4).

Ya da yazarak: boş bir yere tıklayın ▸ **1. Başlangıç** ▸ **Genişlik** 2400 ▸ **Ölçüyü uygula**.

Üç bölme yine eşittir. Kapaklar ve raflar yeni genişliğe uyar.

---

## 4. Çizimle çalışmak

| Ne yaparsınız | Ne olur |
|---|---|
| Bir **bölgeye** tıklama | Bölge seçilir (turuncu çerçeve); altta bölge kontrolleri açılır. |
| Bir **çizgiye** tıklama | Çizgi seçilir; altta çizgi kontrolleri açılır. |
| Çizgiyi, levhayı ya da kenarı **sürükleme** | **İt / çek** (aşağıya bakın). |
| Bir **panele** tıklama | Panel seçilir; altta kaldırma, (alt tablada) baza ve **5. Parça işlemleri** gelir. |
| Boş yere tıklama | Seçim kalkar; mobilyanın bütünü (ölçü, sınır, kapak ayarları, üretim) gelir. |
| **İlişkileri göster** | Her çizginin yanında kuralı ve değeri yazar, örneğin `D1 · sol / alt bölgenin net ölçüsü 1000 mm`. |
| **Dış ölçüler** | Mobilyanın genişliği altta, yüksekliği solda ölçü çizgisiyle her zaman yazar. |
| **Her levhanın ölçüsünü göster** | Her dikmenin boyunu ve her yatay levhanın (alt, üst, ara levha, bir bölmenin rafı) enini levhanın iç yanına yazar; ölçü, onu kesen levhaların üstüne binmez. Ekranda ölçüsünü taşıyamayacak kadar kısa bir levhaya yazılmaz. İşaret kaldırılınca yalnız dış ölçüler kalır; seçim hatırlanır. |

### İt / çek

Tuşa basmadan bir **çizgiyi**, bir **levhayı** (dikme, raf, bölgenin kendi levhası) ya da mobilyanın **kenarını**
(sol, sağ, üst) tutup sürükleyin. Yalnız tuttuğunuz şey gider: **iki yanındaki bölgeler** büyür ya da küçülür, öbür
bütün çizgiler odadaki yerinde kalır. Sabit dikmeler ve raflar bölücüdür; aradaki her bölge serbestçe uzayıp kısalır.

| Ne tutarsınız | Ne olur |
|---|---|
| Bir dikmeyi ya da rafı | Yalnız o kayar; yanındaki iki bölge değişir. Sol üstte iki bölgenin net ölçüsü yazar: `D1 +100 mm · S2 982 mm \| S4 182 mm`. |
| Sağ kenarı | Mobilya sağa uzar; yalnız en sağdaki bölme genişler. |
| Sol kenarı | Mobilya **sola** uzar; içindeki her şey odada yerinde kalır (tuvalin başlangıç noktası kayar). |
| Üst kenarı | Mobilya yükselir; yalnız en üstteki bölgeler uzar (eşit bölmeler eşit kalır). |
| Alt tablayı | Alt tabla yükselir: baza boşluğu. |
| **Ctrl** + bir çizgiyi, levhayı ya da kenarı | Bir **kopyası** çekilir: bırakıldığı yerde, oradaki bölgeyi bölen aynı tür ve kalınlıkta yeni bir çizgi. Raf çoğaltmanın en hızlı yolu. |

- **Ölçü yazmak:** sürüklerken rakam yazın, Enter'a basın. Çizgide yazdığınız, açtığınız bölgenin **net ölçüsüdür**
  (sağa sürüklüyorsanız soldaki bölge); kenarda mobilyanın genişliği ya da yüksekliği; kopyada iki levha arasındaki
  boşluk.
- **Durma:** bir bölge en az ölçüsünün altına inecekse çizgi **orada durur**, nedeni yazar; bırakınca o yere gider.
- **Yapışma:** bir çizgi başka bir levhanın ortasına yaklaşınca onunla hizalanır (aradaki dikmeden geçerek
  birleştirmek bırakınca sorulur).
- **Hizalı çizgiler** (bir kolun kenarı gibi) bağlı oldukları çizgiyle birlikte gider.
- Eşit bölme çizgisi tek başına eşit kalamaz: bırakınca **sorulur**. Oranla duran bir çizgi tutulup sürüklenince
  "önündeki bölgenin net ölçüsü" kuralına geçer; öbür çizgiler kendi kuralını korur, yalnız değerleri yeni yere göre
  yazılır.
- Tıklamak yalnız seçer; 4 pikselden az kıpırdayan fare hiçbir şeyi itmez.

### Doğrudan düzenleme: Shift, Ctrl+Shift, Ctrl

Fare katıları değil **tasarımı** değiştirir: ilişkiler korunur, parçalar kendi kurallarıyla yeniden hesaplanır.
Sürüklerken canlı önizleme görünür (FreeCAD yeniden hesaplanmaz). Olmayacak bir şekil **kırmızı** çizilir, nedeni durum
satırında yazar ve bırakınca hiçbir şey değişmez. Sol üstte sürüklenen değer yazar.

| Hareket | Ne olur | Örnek |
|---|---|---|
| **Shift + sağ ya da üst kenarı sürükle** | Sınır esner (genişlik ya da yükseklik). Oranlı/eşit bölmeler yeni ölçüye göre dağılır, sabit ölçülü bölmeler korunur, tablalar ve arkalık uzar, kapak/raf/çekmece yeniden hesaplanır. | 800 mm dolabın sağ kenarı 100 mm sağa: 900 mm; ortadaki (oranı 0,5) dikme yeni ortaya geçer. |
| **Ctrl+Shift + alt tablayı sürükle** | Yalnız alt tabla yükselir: **baza boşluğu** oluşur. Yanlar yere kadar iner, bölgeler bazanın üstünden başlar, raflar kurallarına göre yeniden dağılır. | Alt tabla 100 mm yukarı: `baza 100 mm`. |
| **Ctrl+Shift + bir çizgiyi sürükle** | Yalnız o çizgi taşınır, ilişkisinin türü korunur: mesafe mesafe, oran oran kalır. Eşit bölme çizgisi tek başına eşit kalamaz: bırakınca **sorulur** (önündeki bölgenin genişliğini korusun / bölgedeki payını korusun / Vazgeç). | |
| **Ctrl + üst köşeyi sürükle** | Üst kenar eğimli olur (üst kontur). Yanlar ve dikmeler eğime göre kesilir, arkalık yamuk olur, kesim listesi gerçek şekli yazar. Üst tabla varsa eğim boyunca **eğik levha** olarak kurulur (her eğim parçasına bir levha). Eğimli üst konturda her nokta ayrıca tutulabilir (aradaki noktalar sağa-sola da kayar). | Sol üst köşe 300 mm aşağı: `0:420; 800:720`. |
| **Esc** | Sürüklemeyi iptal eder, hiçbir şey gönderilmez. | |
| **Ctrl+Z / Ctrl+Y** (çizim seçiliyken) | Geri Al / Yinele. | |

### Akıllı tutamaçlar: kol, dal, L, T, C, U, basamak

Bir şey seçince çizimde yalnız onunla yapılabilenlerin turuncu **● tutamaçları** belirir (hiçbir şey seçili değilken
tutamaç yoktur):

| Seçim | Tutamaçlar | Sürükleyince |
|---|---|---|
| **Bölge** | Mobilyanın dışına bakan kenarlarında (sol, sağ, üst; boşluğa bakıyorsa alt) | O kenardan, bölge kadar yüksek (geniş) **yeni bir bölüm (kol)** büyür. |
| **Çizgi** (raf, dikme) | Dışarıya değen ucunda ve ortasında | Uçtan: o çizginin yanındaki bölüm dışarı büyür; iki bölüm de olabiliyorsa bırakınca **sorulur** (üstündeki mi altındaki mi). Ortadan: yanındaki bölgeye **dal** — fareyle gösterdiğiniz yükseklikte (genişlikte) yeni bir ortak panel. |
| **Panel** (dış yan, kolun yanı) | O kenar boyunca dışa bakan bölmelerde | Seçilen bölmeden kol büyür. |

- **Levhalar mobilyanın dış çizgisini izler.** Aynı hizadaki dış kenarlar tek levhadır:
  - Bir dolabın yanına bölüm ekleyince üst ve alt tabla kesintisiz uzar.
  - Eski yan levha aynı parça olarak (adı, malzemesi, üretim numarasıyla) **ara dikmeye** dönüşür: yerden üst tablanın
    altına kadar. Gövdenin içi milim değişmez.
  - Kol yalnız üst bölmeden büyürse üst tabla gövdeyle kol boyunca tek parçadır. Eski yan, kolun altında gövdenin yanı,
    üstünde ara dikmedir.
  - Kol kaldırılınca ara dikme yeniden yan olur.
- Kolun kenarları, büyüdüğü bölgenin çevresindeki levhalarla **hizalıdır**: raftan büyüyen kolun alt panosu rafla aynı
  hizadadır ve raf taşınınca (özellik düzenleyicide yazılsa bile) kol da kayar.
- Kolun kendi tutamacını dışarı çekince **sorulur**: "Kolu uzat" ya da "Ötesine yeni bölüm". Yeni bölümle kol arasında
  kolun yan levhası dikme olarak kalır. İçeri çekmek kolu kısaltır.
- Yeni kol, var olan bölgelerden sonraki ilk numarayı alır (S2, S3 varken **S4**). İç kullanım bölgeleri (mobilyayı
  saran kutu, boş şeritler) ondan sonraki numaraları alır.
- Sürüklerken **rakam yazarsanız** ölçü odur (örneğin `450`, Enter ile uygulanır); kenar başka bir bölmenin kenarına
  yaklaşınca ona yapışır. Önizlemede yeni bölüm **yeşil**, mobilyanın dışında kalan yerler **taralı** görünür.
- Aynı işlem her biçimi yapar: L (üst bölmeyi sağa), T (ortadaki bölmeyi yukarı), C (üst ve alt bölmeyi sağa), U (iki
  uç bölmeyi yukarı), basamak (yan yana bölmeleri farklı ölçüde). Sola büyüyünce gövde dünyada yerinde kalır, tuvalin
  başlangıç noktası kayar.
- Aynı şeyler panelde de var: bölge seçiliyken **2. Geometri ▸ Kol büyüt** (← ↑ ↓ → ve ölçü) ve **Bu bölgeyi
  mobilyadan çıkar** (bir kol, kolun bir parçası ya da gövdede bir oyuk; çevresine levhalar kendiliğinden gelir, boş
  kalan şerit kalkar). Mobilyayı ikiye bölecek çıkarma reddedilir.
- **Birleştir / Ayır:** bir çizgiyi Ctrl+Shift ile başka bir çizginin üstüne sürüklerseniz ona **bağlanır** (onu izler).
  Bağlı çizgiyi taşımak ilişkiyi koparacağı için sorulur; çizgi seçiliyken **4. Yeri ve hizası ▸ Bağımsızlaştır** onu
  bulunduğu yerde sabit mesafeye çevirir. Başka çizgilerin izlediği bir çizgi, önce onlar bağımsızlaştırılmadan
  birleştirilemez.

### Levhaları hizalamak ve birbirinden geçirmek

İki levha **levha levhaya** hizalanır: orta düzlemleri bir olur ve öyle kalır. Biri taşınınca, özellik düzenleyicide
yazılsa bile, öteki de kayar. Aradaki ortak panelin iki yanındaki iki levha **birleştirilebilir**: o panelden kesintisiz
geçen tek levha olur.

- **Raf dikmeden geçer:** iki yatay levha (raf, kolun altı ya da üstü, ortak yatay panel). Dikme orada ikiye bölünür:
  levhanın altında kısa bir parça, üstünde kalan parça.
- **Dikme raftan geçer:** bir rafın altındaki ve üstündeki iki ortak dikme. Raf orada ikiye bölünür: dikmenin solunda
  bir parça, sağında kalan parça.

Hiçbir bölgenin iç ölçüsü değişmez; yalnız o kesişimde hangi levhanın geçtiği değişir.

| Hareket | Ne olur |
|---|---|
| **Ctrl+Shift + bir levhayı sürükle** (örneğin kolun alt levhası) | Levha durduğu çizgiyle birlikte taşınır; ortası fareyi izler. Başka bir yatay levhaya yaklaşınca onun **ortasına yapışır**. Çizgi çizgiye değil, levha levhaya yapışır; böylece yarım kalınlık kayma olmaz. Bırakınca, aralarında bir dikme varsa **sorulur**: "Hizala ve birleştir" ya da "Yalnız hizala". |
| **Levha, raf ya da dikme seçiliyken ▸ 4. (Yeri ve hizası / Hizalı ve birleşik levhalar) ▸ Yanındaki** | Aradaki panelin öbür yanındaki levhalar, en yakını önce: "S7:bottom (sağda, −11 mm)", "D3 (üstte, +10 mm)". **Hizala** seçileni bu levhaya getirir; **Hizala ve birleştir** ayrıca tek levha yapar. |
| **Birleşik levhaları ayır** | Levhalar yeniden ayrı olur, hizalı kalır, bölünen panel yeniden tek parçadır. |
| Komutla | `canvas_align` (`board`, `to`, `join`) ve `canvas_separate` (`board`). |

- Birleşik levha, ilk adı verilen levhanın parçasıdır: adı, malzemesi, üretim numarası onundur. Öbür levhanın parçası
  kalkar.
- **Ayarlar korunur:**
  - Ayırınca geri gelen levha, birleşik levhanın malzemesini, kenar bandını, lif yönünü, referans yüzünü ve
    bağlantılarını alır.
  - Bölünen panelin yeni parçası (`D2:D4`: "D4 altında", `D1:D2`: "D2 solunda") o panelin ayarlarını alır.
  - Yeni parçalar fiziksel olarak yeni levhalardır; adları ve üretim numaraları yenidir.
- Aynı raf birden çok dikmeden geçebilir: üç bölmenin rafları birleştirilince tek raf olur, iki dikme de bölünür.
- Reddedilenler:
  - yatay levhayla dikme;
  - bir bölgenin yan levhası (raftan geçecek dikme ortak panel olmalı);
  - eğimli üst boyunca uzanan levha;
  - aralarında tek bir ortak panel olmayan iki levha;
  - derinliği farklı levhalar;
  - aynı kesişimde iki yönlü birleşim.
- Zeminde ya da sınırda duran bir levha tek başına taşınamaz; öbürü ona hizalanır.
- Birleşik bir levhayı kaldıran ya da yerinden oynatan değişiklik (çizgiyi birleştirmek, paneli çıkarmak) nedeni
  söylenerek reddedilir: önce ayırın.

### Farklı geometriler: eğim, pah, açılı yan, kapalı eğimli üst

Her bölümün üstü kırık bir çizgi olabilir; levhalar onu izler. Eğim boyunca **kapalı üst tabla** kurulur (eğik levha),
altındaki yanlar, dikmeler ve arkalık eğime göre kesilir, raflar en alçak noktanın altında kalır.

| Hareket | Ne olur |
|---|---|
| **Ctrl + bir üst köşeyi aşağı sürükle** | O bölümün üstü eğimli olur. Bir bölge seçiliyse (ve üstü dışarıdaysa) yalnız **o bölümün** üstü — örneğin raftan büyüyen kola rampa; seçim yoksa bütün mobilyanın üstü. |
| **Ctrl + bir üst köşeyi içeri sürükle** | Köşe **kesilir** (pah): yan 45° açıyla, ya da fareyi aşağı da indirdiyseniz oraya kadar eğik iner. Dik bir kontur parçası **açılı yan** levhası olur, düşey yan altta kısa bir parça olarak kalır. |
| **Ctrl + konturun ara noktasını sürükle** | Nokta iki komşusu arasında serbestçe kayar (mahya, kırık çatı). |
| Komutla | `canvas_top` — `space` verilirse o bölümün, verilmezse sınırın üstü. |

Bu iki kuralla yapılabilenler: yamuk, üçgen, çatı (Λ), çapraz basamak, eğimli kollu L, açılı uçlu TV ünitesi.

**Eğim altına kapak:** eğime kadar uzanan bir bölgeye kapak verin; kapak eğime göre kesilmiş olarak kurulur.

- Kapağın üst kenarı üstündeki eğim parçasını izler: üst levhayı bindirmede kapak aralığının yarısı kadar, içten
  kapakta levha kalınlığı ile aralık kadar aşağıda.
- Tek kapak, iki yanında levha varsa **uzun kenarına** menteşelenir.
- Menteşeler ve kulp kapağın gerçek kenarlarına göre yerleşir: kısa kenarda menteşe, kesilen köşenin altında kalır.
- Çatı mahyası (Λ) altında iki kapak verirseniz, köşe ortadaysa her kapak kendi eğim parçasına göre kesilir.

Yapılamayanlar açıkça söylenir:
- Sol ve alt kenar esnetilmez (tuval solda ve yerde yerini korur); yan paneller tek başına taşınmaz; alt köşeler yerde
  kalır.
- 5°'den yatık ve 85°'den dik eğim reddedilir.
- İki eğim parçasının altına düşen tek arkalık ya da tek kapak reddedilir: köşede dikey bir çizgiyle bölün.
- Eğim altında çekmece ve üstten menteşeli klapa reddedilir: kapak verin ya da eğimin altına yatay bir çizgi koyun.
- Kol yerin altına büyümez; başka bir kola giren kol ve mobilyayı ikiye bölecek çıkarma reddedilir.
- Eğimli bir üstten yukarı kol büyümez (önce yana büyütün).
- Eğimler yalnız üst kenarlarda tanımlanır. Açılı yan, üst konturun dik bir parçasıdır, yani yan, üst köşeden aşağı
  doğru iner; alt köşeden yukarı açılan yan (ters yamuk) yoktur.

Her değişiklik **tek Geri Al adımıdır** (FreeCAD ▸ Düzen ▸ Geri Al, Ctrl+Z).

---

## 5. Bölge kontrolleri (bir bölgeye tıklayınca)

Gruplar: **2. Geometri** (ölçü ve bölme), **3. İç donanım** (işlev ve kendi panelleri), **4. Derinlik ve en az
ölçü** (kapalı gelir, başlığına tıklayınca açılır).

### Ölçü: net genişlik ve yükseklik (hassas ayar)
Bölgeye tıklayınca **Net genişlik** ve **Net yükseklik** kutularında bugünkü ölçüsü (levhaların içinden) yazar. Yeni
ölçüyü yazın: çizim sonucu **hemen gösterir**, altındaki not neyin kaydığını ve hangi bölgenin ne olacağını yazar
(örneğin `D1 kayar · S2 573 → 400 mm · S3 573 → 746 mm`). **Ölçüyü uygula** ya da Enter tek adımda uygular; başka
yere tıklamak vazgeçer.

Bölgenin bir kenarı kayar; fareyle itmekle aynıdır: o kenarın öbür yanındaki bölge farkı verir ya da alır, öbür
bütün çizgiler yerinde kalır. Hangi kenarın kayacağını yanındaki kutu söyler:

| Seçim | Ne kayar |
|---|---|
| **Otomatik** | Sağında (üstünde) bir çizgi varsa o; yoksa solundaki (altındaki) çizgi, böylece mobilyanın ölçüsü değişmez; bölge bütün genişliği kaplıyorsa mobilyanın kendi kenarı. |
| **Sağ / Üst kenar kayar** | O kenar. Mobilyanın kenarıysa mobilya büyür ya da küçülür. |
| **Sol / Alt kenar kayar** | O kenar. Mobilyanın sol kenarıysa mobilya sola doğru uzar (odadaki yeri korunur). Yerde duran alt kenar kaymaz: yüksekliği üstten verin ya da bazayla yükseltin. |
| **İki kenar, yarı yarıya** | Her iki kenar farkın yarısı kadar; bölgenin ortası yerinde kalır. |

- **Ortadaki bölme** (iki yanı çizgi): Otomatik sağdaki çizgiyi kaydırır, sağdaki komşu farkı öder.
- **Kenardaki bölme** (bir yanı mobilyanın kenarı): Otomatik içerideki çizgiyi kaydırır, mobilya ölçüsü korunur.
  Mobilyayı büyütmek için dış kenarı seçin.
- **Eşit bölmeler:** kayan çizgi eşit bölme çizgisiyse "önündeki bölgenin net ölçüsü" kuralına geçer; zincirin geri
  kalanı kendi arasında eşit kalır. Komşular da paylaştığı için çizgi, istenen ölçü tam tutana kadar kaydırılır.
- **Çakışma:** komşu bölge en az ölçüsünün (50 mm ya da kendi en az açıklığı) altına inecekse ölçü uygulanmaz; not,
  bu yolla verilebilecek **en büyük (en küçük) ölçüyü** ve nedenini yazar (`S4 bu yolla en çok 805 mm genişlik
  olabilir: …`). Öbür kenarı seçmek ya da komşuyu küçültmek çözer.
- Bölünmüş bir bölge de (iç bölmeleriyle) ölçü alabilir; içindekiler kendi kurallarına göre yerleşir.

### Bölme
- **Böl: N eşit bölge, yan yana / üst üste:** bölgeyi N eşit parçaya böler; `2` (varsayılan) ortadan ikiye ayırır.
  Paneller düşüldükten sonra net ölçüler eşittir ve ölçü değişince de eşit kalır. Sonra çizgiyi sürükleyerek ya da
  ölçü yazarak yerine koyarsınız; iki eşit bölgenin tek çizgisi sürüklenince soru sorulmaz, çizgi bırakıldığı yerde
  kalır. (Eski "Dikey / Yatay çizgiyle böl" düğmeleri `2` eşit bölgeyle aynı işi yaptığı için kaldırıldı.)
- **Çizgi ortak panel olsun:**
  - İşaretliyse çizgi tek bir levhadır ve iki bölge onu paylaşır. Aynı levha iki kez üretilmez.
  - İşaretsizse **referans çizgisi** olur: levha yoktur, sadece ayrımdır. Gerekirse iki taraf kendi panelini alır.

### İşlev
| Seçim | Ayarlar | Not |
|---|---|---|
| **Raflar ve kapaklar** | Raf adedi (0–20), kapak adedi (0–2), tek kapakta menteşe | İkisi de `0` (varsayılan): açık niş. Yalnız raf: açık raflı bölme. Kapak verilirse raflar kapağın arkasında kalır. Tek kapakta menteşe: Otomatik / Soldan / Sağdan / Klapa üstten / Klapa alttan; iki kapak hep dış kenarlarından menteşelenir. |
| **Çekmeceler** | Çekmece adedi (1–8) | Eşit yükseklikte, üst üste. |

Seçimi yapıp **Uygula**'ya basın.

### Ortak kapak (birden çok bölgeye tek kapak)
1. Çizimde bir bölgeye tıklayın, sonra **Shift** (ya da Ctrl) basılıyken öbür bölgelere tıklayın. Tekrar tıklamak
   bölgeyi seçimden çıkarır. Seçilen bölgelerin hepsi turuncu çerçevelenir.
2. Altta **3. İç donanım** açılır: kapağın ölçüsü yazar (`1800 × 600 mm kapak.`). Geniş kapakta yan yana **2 kapak**
   önerilir. Kapak adedini ve tek kapakta menteşeyi seçin ▸ **Ortak kapak ver**.

Kurallar ve uç durumlar:
- Seçilen bölgeler birlikte **tek bir dikdörtgen** oluşturmalı: üst üste iki bölge (aradaki raf kapağın arkasında
  kalır), yan yana iki bölme (aradaki dikme arkada kalır), gövdenin bir bölmesi ile yanındaki kol. L biçimli ya da
  boşluklu bir seçimde düğme kapanır ve nedeni yazar.
- Bölünmüş bir bölge, içindeki bölgelerin yerine geçer.
- Bölgeler raflarını korur; kendi kapak ya da çekmeceleri kaldırılır. Arkada kalan raflar ve ara levhalar menteşe
  deliklerinin yolundan çekilir.
- Kapak, menteşe tarafı boyunca uzanan **tek levhaya** asılır. O tarafta levha yoksa ya da iki ayrı levha varsa öbür
  taraftan menteşeleyin.
- Kapak komşu bölgelerin kapaklarının üstüne taşmaz: kenarı, dikdörtgenin en içteki kenarına göre alınır.
- Eğim altındaki bölgelere ortak kapak verilmez (eğime göre kesilmez); onlara kendi kapaklarını verin.
- Ortak kapağın arkasındaki bir bölgeye tıklayınca bu yazılır; rafları oradan verilir. Kendi kapağı verilemez.
  **Ortak kapağı kaldır** kapağı kaldırır.
- Arkadaki bir bölgeyi bölerseniz iki yarısı da kapağın arkasında kalır; geri birleştirince yine öyle. Bölgeyi
  mobilyadan çıkarırsanız ortak kapak da kalkar.

### Derinlik ve en az açıklık
- **Kendi derinliği:** bölge önden bu kadar derin olur. 0 yazarsanız ayrıldığı bölge kadar derin olur. Örnek: TV
  ünitesinde 350 mm'lik sığ bir raf kulesi.
- **En az net genişlik / yükseklik:** bölgenin korunacak en küçük ölçüsüdür. Bir değişiklik bölgeyi bundan küçük
  yapacaksa **reddedilir** ve nedeni yazılır. Örnek: gardıropta askı bölümü en az 1400 mm yüksek kalsın.

### Kendi panelleri (arkalık dahil)
Bölgenin sol/sağ/alt/üst/arka kenarına kendi levhasını ekler; **Arka** işaretlenirse bölgenin arkalığıdır. Ortak
panelin olduğu kenarın kutusu kapalıdır, çünkü orada zaten levha var. Örnek: referans çizgisiyle ayrılmış iki bölgenin her birine ayrı yan.

---

## 6. Çizgi kontrolleri (bir çizgiye tıklayınca)

- **2. Geometri — Çizgi:** Referans çizgisi ↔ Ortak panel, ve panel kalınlığı; iki bölgeyi birleştirme.
- **4. Yeri ve hizası — Konumu** (çizginin nerede duracağının kuralı; mobilya esnetilince çizgi bu kurala göre
  yer değiştirir):

| Kural | Anlamı | Ne zaman kullanılır |
|---|---|---|
| **soldan / alttan** | Bölgenin sol (alt) kenarından şu kadar mm | Sabit bir ölçü |
| **sağdan / üstten** | Sağ (üst) kenardan şu kadar mm | Sağa yaslı bir bölme |
| **sol / alt bölgenin net ölçüsü** | Soldaki (alttaki) bölgenin **içi** şu kadar kalsın | "Askı bölmesi tam 1000 mm net" |
| **sağ / üst bölgenin net ölçüsü** | Sağdaki (üstteki) bölgenin içi şu kadar kalsın | "Üstteki raf alanı 400 mm" |
| **oran** | Bölgenin şu kadarı (0,01–0,99) | Ölçü büyüyünce orantılı kalsın |
| **eşit bölgeler** | N eşit parçanın biri | Eşit bölmelerle gelir |

- Kural değiştirince çizgi yerinde kalır; değer yeni kuralın diliyle yazılır. **Uygula** deyince yerleşir.
- **İki bölgeyi birleştir:** çizgiyi kaldırır. Yalnızca iki tarafı da bölünmemişse olur; önce içteki bölmeleri
  birleştirin.
- Oran ya da eşit kurallı bir çizgiyi **normal** sürüklerseniz (it / çek) çizgi "sol / alt bölgenin net ölçüsü"
  kuralına geçer. İlişkinin türünü korumak için **Ctrl+Shift** ile sürükleyin (bkz. bölüm 4).
- **5. Parça işlemleri** (yalnız ortak panelde): panelin malzemesi, kenar bantları, delikleri ve bağlantıları Bağlı
  Parça sayfasında açılır.

---

## 7. Kapak ayarları (bütün tuvalin kapak ve çekmeceleri)

Boş bir yere tıklayın ▸ **3. İç donanım** grubunu açın:

- **Kapaklar:**
  - **Levhaların üzerinde (bindirme):** kapak yan levhayı tamamen kaplar. İki bölmenin ortak panelinin ise yarısını
    kaplar, böylece yan yana iki kapak hiç çakışmaz.
  - **Bölgenin içinde (gömme):** kapak boşluğun içine oturur; raflar ve çekmece kutuları kapak kalınlığı kadar geride
    durur.
- **Kapak çevresindeki boşluk**, **Kapak kalınlığı**, **Kulp** (çubuk, düğme, bas-aç, yok), **Kulp delik aralığı**.
- **Bütün kapaklara uygula.**

Kendiliğinden yapılanlar:

- **Menteşe tipi:** dış levhaya bindiren kapakta *düz*, ortak panele bindirende *yarım deve boynu*, gömmede *tam deve
  boynu*.
- **Menteşe adedi:** kapak boyuna göre seçilir. Projenizin üretim kuralı varsa ("kapak 600 mm'den uzunsa 3 menteşe")
  o uygulanır. Menteşeler raflara denk gelmez, 35 mm uzağa kayar.
- **Delikler:**
  - Ø35 menteşe kabı kapağa, taban delikleri takıldığı levhaya açılır.
  - Ray delikleri yan levhalara ve kutu yanlarına açılır.
  - Kutu vidaları, ön vidaları ve kulp delikleri de açılır.
- **Çekmece kutusu:** iki yan, ön, arka ve alt ayrı levhalardır; ray boyu derinliğe göre seçilir (250–600).

---

## 8. Sınır: ölçü, baza, eğimli tavan, şablon

Boş bir yere tıklayın: ölçü ve şablon **1. Başlangıç**'ta, sınırın panelleri, baza ve üst kontur **2. Geometri**'dedir.

### Ölçü
Genişlik, yükseklik, derinlik ▸ **Ölçüyü uygula** (ya da Shift ile kenarı sürükleyin). İlişkiler korunur.
Kenarı Shift'siz sürüklerseniz yalnız o kenardaki bölme uzar (it / çek); sol kenar da çekilebilir.

### Sınırın panelleri
**Kenarlarındaki paneller** kutuları dış sınırın sol, sağ, alt, üst ve arka levhasını ekler ya da kaldırır. Çizimde bir
panele tıklayıp **Bu paneli kaldır** da aynısını yapar.

### Baza
**Baza** alanına alt tablanın yerden yüksekliğini yazın ▸ **Uygula** (ya da alt tablayı yukarı
sürükleyin). Yanlar yere kadar iner; alt tabla, arkalık, raflar, kapaklar ve çekmeceler bazanın üstünde yeniden
hesaplanır. Alt tabla yoksa ya da bir bölge en az açıklığının altına inecekse reddedilir. `0` bazayı kaldırır.

### Eğimli ya da kırık üst (çatı katı, merdiven altı)
**Üst kontur** alanına soldan sağa `x:yükseklik` noktaları yazın, `;` ile ayırın:

| Örnek | Ne verir |
|---|---|
| `0:1400; 2400:2200` | Soldan sağa yükselen düz eğim |
| `0:1000; 1600:2200; 2400:2200` | Önce eğim, sonra düz tavan (çatı katı) |
| `0:1500; 1200:2200; 2400:1500` | Mahya (iki tarafa iner) |
| *(boş)* | Düz üst (eğimi kaldırır) |

**Üst konturu uygula**'ya basın (ya da Ctrl ile bir üst köşeyi sürükleyin). Sonuç:

- Eğimin altındaki yanlar, dikmeler ve arkalıklar eğime göre **yamuk / açılı** kesilir. Kesim listesinde "yamuk" notu
  çıkar.
- Raflar eğimin en alçak noktasının altında kalır.
- **Konturun kırılma noktasına bir dikey çizgi koyun** (örnekte x = 1600). Arkalık iki eğimin altına düşemez.

Eğimle yapılamayanlar (nedeniyle reddedilir):

- Sınırın **Üst** paneli varsa eğim boyunca eğik levha olarak kurulur (kapalı eğimli üst); istemezseniz Üst panelini
  kaldırın.
- Eğime kadar uzanan bölgeye kapak eğime göre kesilerek kurulur (bölüm 4). Çekmece ise kesilmez: o bölgeyi yatay
  bir çizgiyle bölün ve çekmeceleri alttaki bölgeye verin.

### Şablon olarak sakla
**Şablon adı** yazın ▸ **Şablon olarak kaydet**. Bir sonraki tuvalde **Başlangıç** listesinde görünür.

---

## 9. Şablondan başlamak

1. **＋ Yeni tuval** ▸ **Başlangıç** listesinden bir şablon seçin. Ölçüler kendiliğinden dolar.
2. İsterseniz genişlik, yükseklik, derinliği değiştirin ▸ **Sınırı oluştur**.

Freeniture ile gelen şablonlar:

| Şablon | İçinde |
|---|---|
| Üç bölmeli TV ünitesi | 3 eşit bölme; iki yan kapaklı, orta raflı |
| Askı bölmeli ve çekmeceli gardırop | 1000 mm net askı bölmesi (en az 1400 yükseklik), üstte raf yeri, yanda 3 çekmece ve raflı kapak |
| Alt kapaklı kitaplık | Altta iki kapaklı dolap, üstte raflar, yanda raf kulesi |
| Eğik tavan altı dolap | Çatı katı eğimi, eğim altında raflı bölmeler, düz tarafta çekmeceler ve raflar |

Şablon kapalı bir kutu değildir. Oluştuktan sonra her bölgeyi bölebilir, birleştirebilir, işlevini değiştirebilirsiniz.

---

## 10. FreeCAD tarafında

- **Model ağacı:** her tuval bir grup (`Tuval 1` …). İçinde saydam yeşil **bölge kutuları** vardır; bunlar sadece
  görsel yardımdır, üretime girmez. Levhalar ayrı bağlı parçalardır, adları tuvalin adıyla başlar (`TV ünitesi · S2
  kapak 1`).
- **Özellik düzenleyiciden ölçü:** tuvalin **`<tuval adı> · Parametreler`** nesnesinde `Width`, `Height`, `Depth` ve mm ile duran her
  çizgi için `D1`, `D2`… vardır. Buraya yazdığınız değerle levhalar ve kapaklar FreeCAD'in kendi hesabıyla yer
  değiştirir.
- **Geri Al / Yinele:** her tuval değişikliği tek adımdır.
- **Kaydet / aç:** tasarım dosyanın içinde saklanır.
- **Levhaya kendi ayarınızı vermek:** çizimde panele (ya da ortak panele) tıklayın ▸ **5. Parça işlemleri** ▸
  **Bu panelin malzemesi, kenar bantları, delikleri ve bağlantıları…**. Bağlı Parça sayfası o levhayla açılır;
  oradaki **← Tuvaline dön** sizi geri getirir. Tuval değişince bu ayarlar korunur; tuval yalnızca levhanın yerini,
  ölçüsünü ve kalınlığını yönetir.

### Çizimler ve listeler
Tuvalin levhaları dolaplarınkiyle aynı çıktılara girer. Tuval sayfası açıkken (ya da hiçbir dolap seçili değilken)
**Çizimler ve listeler** seçili tuvali gösterir:

| Sekme | Tuvalde ne görünür |
|---|---|
| **Çizim** | Tuvalin ön görünüşü (çizim sayfasındaki gibi). Çizim PDF'i şimdilik yalnız dolaplar için. |
| **Delikler** | Tuvalin bütün levhaları (ortak panel bir kez), menteşe, ray, kulp ve bağlantı delikleriyle. |
| **Kesim listesi** | "Seçili dolap ya da tuval": tuvalin levhaları, proje boyunca aynı parça numaralarıyla. **Kesim listesi CSV** de bu kapsamla yazar. "Tüm proje" dolapları ve tuvalleri birlikte verir. |
| **Plaka planı, Donanım, Maliyet** | Bütün proje (tuvaller dahil). |
| **CNC dosyaları** | "Formdaki dolap ya da seçili tuval" kapsamında tuvalin delikli levhaları ve kesim dış hatları. |

Bölge kutuları ve referans çizgileri üretim parçası sayılmaz; yalnız gerçek levhalar listelenir. **6. Üretim** ▸
**Parçaları denetle** her levhanın yapılabildiğini ve deliklerinin çakışmadığını söyler.

---

## 11. Mevcut modeli tuvalde düzenlemek

Var olan bir dolabı ya da bir FreeCAD modelini sıfırdan çizmeden tuvale getirebilirsiniz:

1. Modeli seçin: 3B görünümde dolabın bir levhasına tıklayın (ya da dolap listesinden seçin). Freeniture dolabı olmayan bir
   model için levhalarını (katılarını) ya da onları içeren grubu seçin.
2. Araç çubuğunda ya da **Freeniture ▸ Tasarım** menüsünde **Tuvalde düzenle**'ye basın (ya da Tuval ▸ **＋ Yeni tuval** ▸ **⇲ Seçili modeli tuvalde
   düzenle…**).
3. Önizleme penceresi açılır:
   - tuval kopyasının ön görünüşü;
   - ✓ ile neyin neye dönüştüğü (örneğin `Sol yan → sınırın Sol Yan paneli`);
   - — ile **aktarılmayanlar ve nedeni** (tezgâh, baza tahtası, çerçeveli kapak, düz olmayan katı…). Bunlar kaynakta
     kalır;
   - açık kalan sorular (örneğin "bölmeler eşit kalsın mı, genişlikleri mi korunsun?"). Dolabın kendi değerleri
     varsayılanı seçer; değiştirince önizleme yenilenir.
4. **Tuval kopyasını oluştur**: kopya modelin **yanına** yapılır, tek Geri Al adımıdır. **Kaynak model değişmez.**
   "Kopyadan sonra modeli gizle" işaretliyse kopya modelin yerine konur ve model gizlenir. Model gizli kaldıkça kesim
   listesinde, etiketlerde, çizimlerde ve CNC dosyalarında yerini kopya alır: aynı mobilya iki kez sayılmaz. Bağlı
   parçalar ona bağlı kalır. Model yeniden gösterilirse yine sayılır.

| Kaynak | Nasıl okunur |
|---|---|
| **Freeniture dolabı** | Kendi parçaları ve parametreleri: dış paneller, baza, dikmeler (eşit bölmeler eşit kalır), sabit tablalar, eşit dağılmış raflar, kapaklar (menteşe tarafıyla) ve çekmeceler. |
| **Bağlı parça montajı, FreeCAD kutuları/katıları** | Levhaların kutularından: dış kutuyu kaplayan levhalar dış panel; bir bölgeyi boydan boya geçen dikmeler ve tablalar çizgi; eşit aralıklı levhalar için raf mı sabit kat mı sorulur; öndeki ince levhalar kapak ya da çekmece. |

Aktarılmayanlar: köşe dolabı ve cihaz boşluğu (reddedilir), tezgâh ve kesimi, dolgu çıtası, dekor uç paneli, cihaz
nişleri, raflar arasındaki çekmeceler, kapak haritası, parça istisnaları, tedarikçi menteşe/rayları; düz levha olmayan
katılar (silindir, biçimli parça), boydan boya bir bölgeyi geçmeyen levhalar. Model döndürülmüşse (önü -Y yönüne
bakmıyorsa) levhalar yanlış okunabilir: önizlemeyi kontrol edin.

---

## 12. İkinci tuval: L masa

API/komut ile yapılır (panelde düğmesi henüz yok):

```json
{"command": "canvas_create", "args": {"size": {"width": 1200, "height": 750, "depth": 600},
 "panels": ["right", "top"], "label": "Dönüş", "attach": {"to": "Canvas", "side": "right"}}}
```

- Yeni tuval, `Canvas` adlı tuvalin sağ ucuna, öne dönük olarak bağlanır (L).
- Ana masanın genişliği değişince dönüş tablası yeni uca gider.
- Ana masa silinirse dönüş olduğu yerde kalır.

---

## 13. Sık görülen uyarılar ve çözümleri

| Uyarı (⚠) | Neden | Ne yapmalı |
|---|---|---|
| "… en az 50 mm olmalı" / "… en az 1400 mm" | Bölge çok küçük kalacak ya da en az açıklığının altına inecek. | Çizgiyi başka yere koyun ya da en az açıklığı düşürün. |
| "D1, S1 dışında kalırdı" | Değer bölgenin dışına taşıyor. | Daha küçük değer verin. |
| "kapak … menteşelenmiş, ama orada takılacağı levha yok" | Menteşe tarafı bir referans çizgisi. | O kenara bölgenin kendi panelini ekleyin ya da menteşeyi öbür tarafa alın (Otomatik seçeneği levhalı tarafı seçer). |
| "çekmece yanlarındaki levhalara takılı raylarda çalışır; … levha yok" | Çekmecenin bir yanında levha yok. | O kenara panel ekleyin ya da çizgiyi ortak panel yapın. |
| "çekmece rayı en az … mm ister" | Bölge raya göre sığ. | Derinliği artırın. |
| "çekmece kutusu en az 60 mm ister" | Çok fazla çekmece var. | Çekmece adedini azaltın. |
| "… arkalığı üst konturun iki parçasının altına düşüyor" | Arkalık kırılma noktasını aşıyor. | Kırılma noktasına dikey çizgi koyun; her bölgeye kendi arkalığını verin. |
| "… eğime kadar uzanıyor: çekmeceler eğime göre kesilmez" | Eğim altındaki bölgeye çekmece verildi. | Kapak verin ya da yatay çizgiyle bölüp çekmeceyi alttakine verin. |
| "… kapak eğimin bir köşesinin altında kalıyor" | Tek kapağın üstünde iki eğim parçası var. | Köşede dikey çizgiyle bölün ya da köşede buluşan iki kapak verin. |

| "Kol mobilyanın başka bir parçasına girer" | Kol, başka bir kolun ya da gövdenin yerine uzanıyor. | Kısaltın ya da başka kenardan büyütün. |
| "… kenarı mobilyanın dışında değil" | Bölgenin o kenarında başka bir bölge var. | Dışa bakan bir kenardan (tutamacın göründüğü yerden) büyütün. |
| "D3, D1 ile hizalı: önce onları bağımsızlaştırın" | Kaldırılacak çizgiyi bir kol izliyor. | Kolun çizgisini seçip **Bağımsızlaştır**'a basın ya da kolu kaldırın. |
| "… panelleri havada kalırdı" | Gövdenin içinden bölge çıkarılmak istendi. | Çizgiyi birleştirin ya da bölgeyi bölün. |

Reddedilen değişiklik modelde **hiçbir şeyi değiştirmez**.

---

## 14. Örnek tarifler

**Gardırop (2400 × 2200 × 600, arkalıklı)**

1. S1 ▸ **Böl** `2` ▸ **yan yana**. Sol bölmeye tıklayın ▸ **Net genişlik** `1000` ▸ Ölçüyü uygula. Askı
   bölmesi tam 1000 mm net olur.
2. Sağ bölge ▸ **Böl** `2` ▸ **yan yana**.
3. Askı bölmesi ▸ **Böl** `2` ▸ **üst üste**; üstteki bölgeye tıklayın ▸ **Net yükseklik** `400` (üstte raf yeri).
4. Alttaki askı bölgesi ▸ **En az net yükseklik** `1400` ▸ Uygula. Askı bölgesi ile üstündeki raf yerini Shift ile
   seçip **Ortak kapak ver** (tek boy kapak), ya da her birine ayrı kapak verin.
5. Sağdaki bölmelerden birini üst üste bölün: alta **Çekmeceler** 3, üste **Raflar ve kapaklar**.

**Kitaplık (asimetrik, bir kısmı açık)**

1. S1 ▸ dikey böl ▸ oran `0,38`.
2. Sağ bölge ▸ dikey böl ▸ *sağ / üst bölgenin net ölçüsü* `420`.
3. Sol bölge ▸ yatay böl ▸ *soldan / alttan* `900`. Alt kısım **Kapaklar** 2, üst kısım **Raflar**.
4. Ortadaki sütun ▸ **Eşit bölge** 4 **üst üste** (ortak raflar). Bölmeleri **Açık** bırakın.
5. Sağdaki kule ▸ **Kendi derinliği** 250 ▸ **Raflar** 6.

**Çatı katı dolabı**

1. **Başlangıç: Eğik tavan altı dolap** seçin ve ölçüleri odanıza göre yazın. Ya da boş sınır çizip **Üst kontur**
   `0:1000; 1600:2200; 2400:2200` verin.
2. Üst paneli işaretlemeyin.
3. x = 1600'de dikey çizgi koyun, eğim tarafını eşit bölün, raflar verin.
4. Düz tarafı yatay bölüp alta çekmece koyun.
