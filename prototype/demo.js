// Fictional households. Only the documented aggregate counts reproduce the source snapshot.
(() => {
  const asOf = '2026-11-27T02:43:12Z';
  const first = [
    'An', 'Bảo', 'Diệu', 'Gia', 'Hoài', 'Khánh', 'Lan', 'Mai', 'Minh',
    'Ngọc', 'Nhật', 'Phúc', 'Quỳnh', 'Tâm', 'Thanh', 'Thiên', 'Thu', 'Trúc',
    'Tuệ', 'Vân', 'Xuân',
  ];
  const second = [
    'Bình', 'Chi', 'Dương', 'Giang', 'Hà', 'Hạnh', 'Hòa', 'Huy', 'Hương', 'Khang',
    'Khôi', 'Lam', 'Linh', 'Ly', 'Mộc', 'My', 'Nam', 'Nghi', 'Nguyên', 'Nhi',
    'Ninh', 'Phương', 'Quân', 'Sơn', 'Thảo', 'Thi', 'Thư', 'Trang', 'Yên',
  ];
  // Province frequencies and individual case/attribute combinations are illustrative.
  const provinces = [
    ['Đồng Tháp', 65], ['Khánh Hòa', 55], ['Nghệ An', 48], ['Vĩnh Long', 44],
    ['Ninh Bình', 42], ['Đồng Nai', 39], ['Cần Thơ', 37], ['Đắk Lắk', 34],
    ['Hà Tĩnh', 29], ['Bắc Ninh', 25], ['Lâm Đồng', 21], ['Thanh Hóa', 18],
    ['Hồ Chí Minh', 15], ['An Giang', 10], ['Huế', 8], [null, 134],
  ];
  const groups = [
    ['Mồ côi', 500], ['Bệnh hiểm nghèo', 47], ['Khuyết tật', 46],
    ['Nghèo khó', 22], ['Tai nạn', 5], ['Khác', 1], [null, 3],
  ];
  const years = [
    ['2022-10-05', '2022-12-31', 36], ['2023-01-01', '2023-12-31', 155],
    ['2024-01-01', '2024-12-31', 148], ['2025-01-01', '2025-12-31', 148],
    ['2026-01-01', '2026-11-20', 134],
  ];
  const days = years.flatMap(([start, end, count]) => {
    const firstDay = Date.parse(start + 'T00:00:00Z');
    const span = Date.parse(end + 'T00:00:00Z') - firstDay;
    return Array.from({length: count}, (_, index) =>
      new Date(firstDay + span * index / (count - 1)).toISOString().slice(0, 10));
  });
  const expand = distribution => distribution.flatMap(([label, count]) => Array(count).fill(label));
  const place = expand(provinces);
  const group = expand(groups);
  const cases = Array.from({length: 624}, (_, index) => {
    // Repeat fifteen names across different episodes to exercise the case-ID join.
    const nameIndex = index % (first.length * second.length);
    const given = first[nameIndex % first.length];
    const family = second[Math.floor(nameIndex / first.length)];
    return {
      id: 'demo-' + String(index + 1).padStart(3, '0'),
      name: 'Nhà ' + given + ' ' + family,
      episode: Math.floor(index / 3) + 1,
      date: days[index] || null,
      province: place[(index * 239) % 624],
      group: group[(index * 197) % 624],
      status: 'active',
      review: (index * 11) % 624 < 24,
      url: null,
      verified: asOf,
    };
  });
  window.MAIAM_DEMO = {cases, asOf, mode: 'demo'};
})();
