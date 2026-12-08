import 'package:flutter/material.dart';

import '../api.dart';
import '../ortak.dart';
import '../tema.dart';

/// Yönetici: kayıtlı müşteri hesaplarının özeti, detayı ve hesap durumu (aktif / askıda).
class MusteriYonetimi extends StatefulWidget {
  const MusteriYonetimi({super.key});

  @override
  State<MusteriYonetimi> createState() => _MusteriYonetimiState();
}

class _MusteriYonetimiState extends State<MusteriYonetimi> {
  final _arama = TextEditingController();
  late Future<Map<String, dynamic>> _veri;

  @override
  void initState() {
    super.initState();
    _yukle();
  }

  @override
  void dispose() {
    _arama.dispose();
    super.dispose();
  }

  void _yukle() {
    _veri = Api.get('/admin/musteriler', {'q': _arama.text.trim()}).then((v) => v as Map<String, dynamic>);
  }

  Future<void> _durumDegistir(Map<String, dynamic> m) async {
    final aktif = m['aktif'] == true;
    final emin = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(aktif ? 'Hesap askıya alınsın mı?' : 'Hesap yeniden etkinleştirilsin mi?'),
        content: Text(aktif
            ? '${m['firma']} (${m['eposta']}) hesabı askıya alınacak. Müşteri giriş yapamaz; geçmiş siparişleri korunur.'
            : '${m['firma']} (${m['eposta']}) hesabı yeniden giriş yapabilecek.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Vazgeç')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: aktif ? kirmizi : yesil),
            onPressed: () => Navigator.pop(c, true),
            child: Text(aktif ? 'Askıya Al' : 'Etkinleştir'),
          ),
        ],
      ),
    );
    if (emin != true) return;
    try {
      await Api.patch('/admin/musteriler/${m['id']}', {'aktif': !aktif});
      if (!mounted) return;
      bildir(context, aktif ? '${m['firma']} askıya alındı' : '${m['firma']} etkinleştirildi');
      setState(_yukle);
    } on ApiHata catch (e) {
      if (mounted) bildir(context, e.mesaj, hata: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>>(
      future: _veri,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) return const Yukleniyor();
        if (snap.hasError) return HataGorunumu(hata: snap.error, tekrarDene: () => setState(_yukle));
        final ozet = snap.data!['ozet'] as Map<String, dynamic>;
        final liste = (snap.data!['musteriler'] as List<dynamic>).cast<Map<String, dynamic>>();
        return ListView(padding: const EdgeInsets.all(28), children: [
          LayoutBuilder(builder: (context, c) {
            final sutun = c.maxWidth >= 1100 ? 4 : (c.maxWidth >= 640 ? 2 : 1);
            final genislik = (c.maxWidth - (sutun - 1) * 16) / sutun;
            return Wrap(spacing: 16, runSpacing: 16, children: [
              for (final k in [
                KpiKart(
                  baslik: 'Kayıtlı müşteri',
                  deger: '${ozet['toplam']}',
                  ikon: Icons.groups_outlined,
                  renk: const Color(0xFF2563EB),
                  alt: '${ozet['aktif']} aktif hesap',
                ),
                KpiKart(
                  baslik: 'Son 30 günde kayıt',
                  deger: '${ozet['son_30_gun']}',
                  ikon: Icons.person_add_alt_1_outlined,
                  renk: yesil,
                ),
                KpiKart(
                  baslik: 'Sipariş veren müşteri',
                  deger: '${ozet['siparis_veren']}',
                  ikon: Icons.shopping_bag_outlined,
                  renk: vurgu,
                ),
                KpiKart(
                  baslik: 'Müşterilerden toplam ciro',
                  deger: tl(ozet['toplam_ciro'] as num),
                  ikon: Icons.payments_outlined,
                  renk: const Color(0xFF7C3AED),
                  alt: 'İptal edilenler hariç',
                ),
              ])
                SizedBox(width: genislik, child: k),
            ]);
          }),
          const SizedBox(height: 24),
          Row(children: [
            SizedBox(
              width: 360,
              child: TextField(
                controller: _arama,
                onSubmitted: (_) => setState(_yukle),
                decoration: const InputDecoration(hintText: 'Firma, yetkili veya e-posta ara', prefixIcon: Icon(Icons.search)),
              ),
            ),
            const SizedBox(width: 12),
            OutlinedButton.icon(
              onPressed: () => setState(_yukle),
              icon: const Icon(Icons.refresh, size: 18),
              label: const Text('Yenile'),
            ),
          ]),
          const SizedBox(height: 16),
          if (liste.isEmpty)
            const BosDurum(ikon: Icons.groups_outlined, baslik: 'Müşteri bulunamadı')
          else
            Card(
              clipBehavior: Clip.antiAlias,
              child: LayoutBuilder(builder: (context, c) {
                return SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: ConstrainedBox(
                    constraints: BoxConstraints(minWidth: c.maxWidth),
                    child: DataTable(
                      headingRowColor: const WidgetStatePropertyAll(zemin),
                      headingTextStyle: const TextStyle(color: gri, fontWeight: FontWeight.w700, fontSize: 12.5),
                      dataRowMinHeight: 58,
                      dataRowMaxHeight: 66,
                      columns: const [
                        DataColumn(label: Text('FİRMA / YETKİLİ')),
                        DataColumn(label: Text('E-POSTA')),
                        DataColumn(label: Text('KAYIT')),
                        DataColumn(label: Text('SİPARİŞ'), numeric: true),
                        DataColumn(label: Text('TOPLAM CİRO'), numeric: true),
                        DataColumn(label: Text('SON SİPARİŞ')),
                        DataColumn(label: Text('DURUM')),
                        DataColumn(label: Text('İŞLEMLER')),
                      ],
                      rows: [
                        for (final m in liste)
                          DataRow(cells: [
                            DataCell(Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('${m['firma']}', style: const TextStyle(fontWeight: FontWeight.w700)),
                                Text('${m['ad_soyad']}', style: const TextStyle(color: gri, fontSize: 12)),
                              ],
                            )),
                            DataCell(Text('${m['eposta']}')),
                            DataCell(Text(_tarih(m['kayit_tarihi']))),
                            DataCell(Text('${m['siparis_sayisi']}')),
                            DataCell(Text(tl(m['toplam_ciro'] as num), style: const TextStyle(fontWeight: FontWeight.w600))),
                            DataCell(Text(_tarih(m['son_siparis']))),
                            DataCell(_HesapRozeti(aktif: m['aktif'] == true)),
                            DataCell(Row(mainAxisSize: MainAxisSize.min, children: [
                              IconButton(
                                tooltip: 'Hesap özeti',
                                icon: const Icon(Icons.visibility_outlined),
                                onPressed: () => _detayGoster(context, m['id'] as int),
                              ),
                              IconButton(
                                tooltip: m['aktif'] == true ? 'Askıya al' : 'Etkinleştir',
                                icon: Icon(m['aktif'] == true ? Icons.block : Icons.check_circle_outline,
                                    color: m['aktif'] == true ? kirmizi : yesil),
                                onPressed: () => _durumDegistir(m),
                              ),
                            ])),
                          ]),
                      ],
                    ),
                  ),
                );
              }),
            ),
        ]);
      },
    );
  }
}

String _tarih(Object? iso) => iso == null ? '—' : tarihBicim(iso as String, saat: false);

class _HesapRozeti extends StatelessWidget {
  const _HesapRozeti({required this.aktif});
  final bool aktif;

  @override
  Widget build(BuildContext context) => aktif
      ? const Rozet('Aktif', renk: yesil, ikon: Icons.check_circle_outline)
      : const Rozet('Askıda', renk: kirmizi, ikon: Icons.block);
}

/// Müşteri hesap özeti: bilgiler, sipariş istatistikleri, en çok alınan ürünler, sipariş geçmişi.
Future<void> _detayGoster(BuildContext context, int id) {
  return showDialog<void>(
    context: context,
    builder: (c) => Dialog(
      insetPadding: const EdgeInsets.all(24),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 760, maxHeight: 720),
        child: FutureBuilder<dynamic>(
          future: Api.get('/admin/musteriler/$id'),
          builder: (context, snap) {
            if (snap.connectionState != ConnectionState.done) return const Yukleniyor();
            if (snap.hasError) return Padding(padding: const EdgeInsets.all(24), child: Text('${snap.error}'));
            final m = snap.data as Map<String, dynamic>;
            final siparisler = (m['siparisler'] as List<dynamic>).cast<Map<String, dynamic>>();
            final urunler = (m['en_cok_alinanlar'] as List<dynamic>).cast<Map<String, dynamic>>();
            return ListView(padding: const EdgeInsets.all(24), shrinkWrap: true, children: [
              Row(children: [
                CircleAvatar(
                  radius: 24,
                  backgroundColor: lacivert,
                  child: Text('${m['firma']}'.isEmpty ? '?' : '${m['firma']}'[0].toUpperCase(),
                      style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 18)),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('${m['firma']}', style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: lacivert)),
                    Text('${m['ad_soyad']} · ${m['eposta']}', style: const TextStyle(color: gri)),
                  ]),
                ),
                _HesapRozeti(aktif: m['aktif'] == true),
                IconButton(onPressed: () => Navigator.pop(c), icon: const Icon(Icons.close)),
              ]),
              const SizedBox(height: 20),
              Wrap(spacing: 12, runSpacing: 12, children: [
                _Bilgi('Kayıt tarihi', _tarih(m['kayit_tarihi'])),
                _Bilgi('Sipariş', '${m['siparis_sayisi']}${(m['iptal_sayisi'] as int) > 0 ? ' (+${m['iptal_sayisi']} iptal)' : ''}'),
                _Bilgi('Toplam ciro', tl(m['toplam_ciro'] as num)),
                _Bilgi('Ortalama sepet', tl(m['ortalama_sepet'] as num)),
                _Bilgi('Son sipariş', _tarih(m['son_siparis'])),
              ]),
              const SizedBox(height: 22),
              const Text('En çok alınan ürünler', style: TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
              const SizedBox(height: 8),
              if (urunler.isEmpty)
                const Text('Henüz sipariş yok.', style: TextStyle(color: gri))
              else
                for (final u in urunler)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    child: Row(children: [
                      Expanded(child: Text('${u['urun_adi']}')),
                      Text('${u['adet']} adet', style: const TextStyle(color: gri)),
                      const SizedBox(width: 16),
                      SizedBox(
                        width: 130,
                        child: Text(tl(u['tutar'] as num),
                            textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600)),
                      ),
                    ]),
                  ),
              const SizedBox(height: 22),
              const Text('Sipariş geçmişi', style: TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
              const SizedBox(height: 8),
              if (siparisler.isEmpty)
                const Text('Henüz sipariş yok.', style: TextStyle(color: gri))
              else
                for (final s in siparisler)
                  Container(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: cizgi))),
                    child: Row(children: [
                      SizedBox(width: 130, child: Text('${s['seri_no']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                      SizedBox(width: 130, child: Text(tarihBicim(s['tarih'] as String, saat: false))),
                      Expanded(child: Text('${s['urun_adedi']} ürün', style: const TextStyle(color: gri))),
                      DurumRozeti(s['durum'] as String),
                      const SizedBox(width: 16),
                      SizedBox(
                        width: 130,
                        child: Text(tl(s['toplam_tutar'] as num),
                            textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600)),
                      ),
                    ]),
                  ),
            ]);
          },
        ),
      ),
    ),
  );
}

class _Bilgi extends StatelessWidget {
  const _Bilgi(this.baslik, this.deger);
  final String baslik;
  final String deger;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 160,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: zemin, borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(baslik, style: const TextStyle(color: gri, fontSize: 12)),
        const SizedBox(height: 4),
        Text(deger, style: const TextStyle(fontWeight: FontWeight.w700, color: lacivert)),
      ]),
    );
  }
}
