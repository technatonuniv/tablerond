# Tablerond kullanım kılavuzu

## İlk tartışmanız

1. **Proje ekle** seçeneğine tıklayın. Tablerond’un tartışmayı kaydedebileceği bir klasör seçin. İlk deneme için boş bir klasör kullanın.
2. **Yeni sohbet** seçeneğine tıklayıp sorunuzu yazın. Örneğin “Notlarımı düzenlemek için iki yöntem öner. Her birinin bir avantajını belirt.”
3. Katılımcıları seçin. **Herkese sor** tek modelle de çalışır. Tartışma için en az iki koltuk seçin.
4. Alıcıları kontrol edip **Başlat** düğmesine basın. İstediğiniz an tartışmayı duraklatabilir, bilgi ekleyebilir veya tartışmayı durdurabilirsiniz.

Model kotanızı harcamadan örnek yanıtlarla deneme yapmak için `python run.py --demo --open` komutunu çalıştırın. Demoda bile dosya işlemleri gerçekten yapılır ve eklediğiniz web sayfaları açılır.

## Model bağlama

CLI, bilgisayarınızda kurulu bir programdır. API ise Tablerond’un bir modele doğrudan ulaşmasını sağlar. İkisini aynı sohbette kullanabilirsiniz.

- Claude Code veya Codex CLI için katılımcının ayarlarını açın ve gerekirse oturum açın.
- API için **API ekle** seçeneğine tıklayın. Anahtarınızı aldığınız hizmeti ve bölgeyi seçin. Model kimliğini eksiksiz girin ve verilerin nereye gideceğini kontrol edin. Anahtarı yalnızca anahtar alanına yapıştırın.
- Ollama veya LM Studio için güvendiğiniz bir yerel sunucu başlatıp yerel model kimliğini girin. Sunucunun verileri buluta iletmediğinden emin olun.

**Anahtarı bu bilgisayarda hatırla** seçeneği işletim sisteminizin korumasını kullanır. Bu seçeneği yalnızca güvendiğiniz bir kullanıcı hesabında açın. Aksi hâlde anahtar sunucu durana kadar kullanılabilir. **Anahtarı sil** kayıtlı anahtarı da kaldırır. Yalnızca tarayıcıyı kapatırsanız sunucu çalışmaya devam eder.

Profil kaydetmek istek göndermez. **Dene** düğmesine basmak ücret doğurabilir. Sohbet uygulaması aboneliğiniz API erişimini kapsamayabilir.

Tablerond yüklü CLI araçlarını otomatik olarak arar. Bulunmayan bir araç için katılımcının yanındaki klasör simgesine tıklayıp programı seçin veya tam yolu yapıştırın. Otomatik aramaya dönmek için **Otomatik bul** seçeneğini kullanın.

## Paylaşılacak bilgileri seçme

Bir API katılımcısı için **Proje erişimi** seçeneğini açın. Klasörü ve modeli kontrol edin. Seçimleriniz bu projedeki bu profil için geçerlidir.

- **Her istekte** gönderimden önce metnin tamamını okuyabilirsiniz. Reddederseniz hiçbir şey gönderilmez.
- **Sohbet başına bir kez** varsayılan ayardır. Durdurma, dallandırma veya yeniden başlatma sonrasında tekrar onay verin.
- **Serbest tartışma** seçili profilin her defasında izin istemeden yanıt vermesini sağlar. Harcama limitleri geçerliliğini korur.

Varsayılan olarak yalnızca sohbet metni paylaşılır. Dosyalar ve web sayfaları veya Git değişiklikleri için ayrıca izin verin. Bir dosyayı paylaşmasanız bile yanıtlarda ve alıntılarda o dosyadan bilgiler bulunabilir. Erişimi değiştirmek gönderilmiş verileri geri almaz.

## Sohbeti yönlendirme

**Tartışma** modunda katılımcılar birbirlerine yanıt verir. **Kör tur** önce bağımsız görüşleri toplar, ardından tartışmayı başlatır. **Herkese sor** modunda yanıtlar birbirinden bağımsız kalır.

Rol atamak veya ikinci bir koltuk eklemek için **Roller ve koltuklar** bölümünü açın. Tek bir katılımcıya seslenmek için `@Codex` yazın. **Duraklat** devam eden yanıtların tamamlanmasını bekler. **Durdur** tartışmayı keser ve geçmişi korur.

Kararları ve sonraki adımları bir arada görmek için **Özet** isteyin. Bir anlaşmazlığı **Hakem** inceleyebilir. Konuşmayı kimlerin alacağını kontrol edin.

## Materyal paylaşma

Metin dosyası ekleyin, proje dosyası seçin, web sayfası ekleyin veya Git değişikliklerini seçin. Göndermeden önce seçiminizi gözden geçirin. Mesajlara ve eklere parola ya da özel anahtar koymayın.

Doğrudan API ile bağlanan katılımcılar proje klasörüne veya görsellere erişemez. İzin verilen metni alırlar. Buna tartışma ve materyallerin en fazla son 60.000 karakteri dâhildir. CLI proje dosyalarını okuyabilir. Yalnızca güvendiğiniz komutları kullanın.

## Maliyetleri kontrol etme

Düşük bir günlük çağrı limitiyle başlayın. Bir profilin tüm koltukları ve sohbetleri aynı kotayı kullanır. Deneme çağrıları, özetler ve hükümler de sayılır.

Yanıt uzunluğunu ve bir milyon token başına her iki fiyatı ayarlamak için **Ad, limitler ve fiyatlar** bölümünü açın. Token küçük bir metin parçasıdır. **Diğer seçenekler** bölümünde sohbetin tamamına limit koyabilirsiniz.

Dolar tutarları tahminidir. Tablerond, göndermeden önce en uzun olası yanıtın maliyetini ayırır. Kullanım bilinmiyorsa tahmin korunur. İsteği durdursanız bile ücret alınabilir. Sağlayıcı tarafında da limit belirleyin.

## Önerilen değişiklikleri inceleme

Çalışma modu varsayılan olarak kapalıdır. Claude Code ve Codex CLI ayrı bir Git dalında doğrudan düzenleme yapabilir. Uyumlu API profilleri Git kullanan veya kullanmayan ayrı bir kopyada Tablerond araçlarını talep edebilir.

Sohbette veya ekip üyesinin kartında **Working copies** bölümünü açın. Mevcut ve yeni UTF-8 dosyaları için göreli yolları girin. Yazma izinlerini ve araçları ayrı ayrı seçin. Git son commit’i temel alır ve yerel değişiklikleri dışarıda bırakır. Alıcıyı, isteği ve önerilen işlemi inceleyin. Denetimler metin veya JSON kuralları kullanır. Derleme, kaynak dosyaları bir ZIP arşivinde toplar. Uygulamadan veya dışa aktarmadan önce karşılaştırmanın tüm sayfalarını okuyun.

- **Dalı sakla** ayrı dalda bir commit oluşturur.
- **Çalışma klasörüne uygula** değişiklikleri commit etmeden çalışma klasörünüze aktarır.
- **Sil** ayrı kopyada yapılan değişiklikleri siler.

Git bir sorun bildirirse yeniden denemeden önce çalışma kopyasını inceleyin.

## Ekipler, inceleme ve yedekleme

**Teams → New team** bölümünü açın. Bir mimar seçin, hedefi açıklayın ve her satıra bir kabul ölçütü yazın. İnceleme yapacak kişileri ekleyin ve ortak çağrı sınırını belirleyin. Tek bir isteği inceleyin veya sınırlı bir dizi isteği onaylayın. Yinelenen düzenlemeler ayrıca izin gerektirir. **Forecast and usage** bölümünde kullanımı izleyin. Tahmin sınırı değiştirmez.

Kimlerin üye ekleyebileceğini ve görev devredebileceğini seçin. Gelişmiş ayarlarda izin verilen yolları ve yazma yetkisi olan üyelerin kimliklerini (örneğin S1) belirtin. Düzenleme, test ve ZIP oluşturma izinlerini ayrı ayrı ayarlayın. Paralel görevler için ayrı kopyalar kullanın. Protokolü sınamadan önce alıcıyı kontrol edin. Her adım bir API çağrısı harcayabilir.

Sorular ve öneriler teslim edilen çalışmayı değiştirmez. Talimat verirseniz ilgili görevler yeniden açılır. Bir üyeyi veya grubunu duraklatabilirsiniz. Seçenekleri karşılaştırın, test değişikliklerini gerekçelendirin ve seçtiğiniz sürümü doğrulayın. Kabul sırasında bir veya birkaç parçadan oluşan yerel bir kontrol noktası oluşturulur. Sonraki karşılaştırmalar için doğrulanan hata sayısını kaydedin.

Anlık görüntüyü incelemeye gönderin. Raporun kabulü projeyi değiştirmez. Aktarımı ayrıca onaylayın. Yeniden başlatınca kesilen işlemleri inceleyin. **Checkpoints and backups** bölümünde saklanacak verileri seçin. Yerel denetim noktaları şifrelenmez. Şifreli yedek parolasını ayrı saklayın. İçe aktarılan veriler etkin olmayan bir arşivde kalır.

Katılımcı panelinde CLI güncellemelerini elle denetleyin veya günlük denetimi açın. Yalnızca herkese açık sürüm bilgileri alınır. Kuruluma siz karar verirsiniz.

## Sohbetleri bulma ve kaydetme

Kenar çubuğundan proje seçin veya bir ifade arayın. Farklı bir yol denemek için bir mesajda **Buradan dallandır** seçeneğini kullanın. Konuşmayı katılımcılar panelinden dışa aktarabilirsiniz. Paylaşmadan önce dışa aktarılan metni kontrol edin.

Sohbetler proje içindeki `.tablerond/` klasöründe tutulur. Bu klasörü Git takibinin dışında bırakın. Bir sohbeti sildiğinizde klasörü `.trash` içine taşınır. Taslaklar uygulamanın veri klasöründe saklanır.

Projeyi listeden kaldırdığınızda sohbetler durur ve dosyalar korunur. Tablerond kayıtlı sohbeti bu cihazda doğrulayamasa da geçmişi okuyabilirsiniz. CLI katılımcıları yeni oturumlar başlatır ve web araması kapatılır.

Tablerond, Codex, Claude Code, Gemini ve Antigravity sohbetlerini tek yerde toplamak için kenar çubuğunda **Kitaplık**'ı açın. Bir kaynağı bağlamak ve önizlemek hiçbir şeyi değiştirmez; neyin ekleneceğini siz seçersiniz. Orada arama yapabilir, dışa aktarabilir, bir arşivi geri yükleyebilir ve bir sohbete burada ya da başka bir istemcide devam edebilirsiniz. Onayınız olmadan hiçbir şey gönderilmez.

## Sorun giderme

- **Yanıt yok** – Onay bekleyen istek, duraklatma, oturum açma gereksinimi veya dolan limit olup olmadığını kontrol edin.
- **Anahtar kullanılamıyor** – Sistem anahtar deposunun kilidini açıp **Yeniden tara** düğmesine basın. Gerekirse anahtarı tekrar girin.
- **HTTP 401 veya 403** – Sağlayıcıyı, bölgeyi ve kimlik doğrulama bilgilerini kontrol edin.
- **HTTP 429** – Yeniden denemeden önce sağlayıcınızın istek sıklığı ve harcama limitlerini kontrol edin.
- **Sayfa kilitli** – Tablerond’u başlatıcıdan tekrar açın. Özel başlatma bağlantınızı kimseyle paylaşmayın.
