import 'package:flutter/foundation.dart';

const double operasyonOrani = 0.15;
const double karOrani = 0.20;

class SepetSatiri {
  SepetSatiri(this.urun, this.adet);

  /// Sunucudan gelen ürün bilgisi: id, urun_adi, kategori, ebat, fiyat, stok ...
  /// Özel ölçü ürünlerinde ayrıca 'ozel' (ölçü tanımı) ve 'ozel_detay' (fiyatlama sonucu) bulunur.
  final Map<String, dynamic> urun;
  int adet;

  int get id => urun['id'] as int;
  String get ad => urun['urun_adi'] as String;
  String get kategori => (urun['kategori'] ?? '') as String;
  double get fiyat => (urun['fiyat'] as num).toDouble();
  bool get ozel => urun['ozel'] != null;
  int get stok => ozel ? 1000000 : (urun['stok'] as int);
  double get tutar => fiyat * adet;
  bool get stokYetersiz => !ozel && adet > stok;
}

class Sepet extends ChangeNotifier {
  final List<SepetSatiri> satirlar = [];
  int _ozelSayac = 0;

  /// Akıllı siparişten gelindiyse müşterinin yazdığı orijinal metin.
  String talep = '';

  bool get bos => satirlar.isEmpty;
  int get toplamAdet => satirlar.fold<int>(0, (t, s) => t + s.adet);
  double get malzeme => satirlar.fold<double>(0, (t, s) => t + s.tutar);
  double get operasyon => malzeme * operasyonOrani;
  double get kar => (malzeme + operasyon) * karOrani;
  double get genelToplam => malzeme + operasyon + kar;
  bool get stokSorunuVar => satirlar.any((s) => s.stokYetersiz);

  void ekle(Map<String, dynamic> urun, int adet) {
    if (urun['ozel'] != null) {
      // her özel ölçü ayrı satırdır; negatif kimlik katalog ürünleriyle çakışmaz
      _ozelSayac++;
      satirlar.add(SepetSatiri({...urun, 'id': -_ozelSayac}, adet));
      notifyListeners();
      return;
    }
    final i = satirlar.indexWhere((s) => s.id == urun['id']);
    if (i >= 0) {
      satirlar[i].adet += adet;
    } else {
      satirlar.add(SepetSatiri(urun, adet));
    }
    notifyListeners();
  }

  /// /ozel-olcu/analiz veya /ozel-olcu/fiyatla sonucunu sepete ekler.
  void ozelEkle(Map<String, dynamic> sonuc, int adet) {
    ekle({
      'urun_adi': sonuc['urun_adi'],
      'kategori': 'OZEL URETIM',
      'fiyat': (sonuc['fiyat'] as Map<String, dynamic>)['birim_fiyat'],
      'stok': null,
      'ozel': sonuc['spec'],
      'ozel_detay': sonuc,
    }, adet);
  }

  /// Yapay zekâ fiyat analizinden seçilen senaryoyu sepete ekler. Satış fiyatı, sepetin %15 operasyon + %20 kâr
  /// eklemesinden sonra aynı tutara ulaşacak baz bedele çevrilir; sunucu fiyatı siparişte yeniden hesaplar.
  void yzEkle(Map<String, dynamic> spec, double satisFiyati, int adet, String senaryo) {
    final baz = satisFiyati / ((1 + operasyonOrani) * (1 + karOrani));
    final olcu = '${spec['en_cm']}x${spec['boy_cm']}${(spec['yukseklik_cm'] ?? 0) != 0 ? 'x${spec['yukseklik_cm']}' : ''} cm';
    ekle({
      'urun_adi': 'ÖZEL ÜRETİM ${(spec['tip'] as String).toUpperCase().replaceAll('_', ' ')} $olcu',
      'kategori': 'OZEL URETIM',
      'fiyat': baz,
      'stok': null,
      'ozel': spec,
      'yz': spec,
      'ozel_detay': {
        'yontem_adi': 'Yapay zekâ fiyat tahmini · $senaryo',
        'kesim_plani': null,
        'malzeme_listesi': <dynamic>[],
      },
    }, adet);
  }

  void adetAyarla(int id, int adet) {
    if (adet <= 0) {
      cikar(id);
      return;
    }
    satirlar.firstWhere((s) => s.id == id).adet = adet;
    notifyListeners();
  }

  void cikar(int id) {
    satirlar.removeWhere((s) => s.id == id);
    notifyListeners();
  }

  void temizle() {
    satirlar.clear();
    talep = '';
    notifyListeners();
  }

  List<Map<String, Object?>> get istekKalemleri => [
        for (final s in satirlar)
          if (s.urun['yz'] != null)
            {'yz': s.urun['yz'], 'kaynak': 'ai', 'adet': s.adet}
          else if (s.ozel)
            {'ozel': s.urun['ozel'], 'adet': s.adet}
          else
            {'urun_id': s.id, 'adet': s.adet},
      ];
}

/// Uygulama genelinde tek sepet.
final Sepet sepet = Sepet();
