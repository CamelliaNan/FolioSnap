//! Zero-dependency pure-Rust multi-page PDF 1.4 writer embedding JPEG image streams.

use image::{codecs::jpeg::JpegEncoder, DynamicImage, RgbaImage};
use std::fs::File;
use std::io::{BufWriter, Write};
use std::path::Path;

fn encode_jpeg(img: &DynamicImage, quality: u8) -> Result<Vec<u8>, String> {
    let rgb = img.to_rgb8();
    let mut buf = Vec::new();
    let mut enc = JpegEncoder::new_with_quality(&mut buf, quality);
    enc.encode(
        rgb.as_raw(),
        rgb.width(),
        rgb.height(),
        image::ExtendedColorType::Rgb8,
    )
    .map_err(|e| format!("JPEG encode failed: {e}"))?;
    Ok(buf)
}

pub fn write_images_to_pdf(images: &[DynamicImage], output_path: &Path) -> Result<(), String> {
    if images.is_empty() {
        return Err("没有可导出的图片".into());
    }

    if let Some(parent) = output_path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("创建目录失败: {e}"))?;
    }

    let file = File::create(output_path).map_err(|e| format!("创建 PDF 失败: {e}"))?;
    let mut w = BufWriter::new(file);

    // Prepare JPEG payloads first
    let mut encoded = Vec::with_capacity(images.len());
    for img in images {
        let jpg = encode_jpeg(img, 92)?;
        encoded.push((img.width(), img.height(), jpg));
    }

    // Object numbering:
    // 1: Catalog, 2: Pages
    // For page i (0..n):
    //   page_obj  = 3 + i*3
    //   img_obj   = 4 + i*3
    //   cnt_obj   = 5 + i*3
    let n = encoded.len();
    let total_objs = 2 + n * 3;
    let mut offsets: Vec<usize> = vec![0; total_objs + 1];
    let mut pos: usize = 0;

    let write_bytes = |out: &mut BufWriter<File>, p: &mut usize, data: &[u8]| -> Result<(), String> {
        out.write_all(data).map_err(|e| e.to_string())?;
        *p += data.len();
        Ok(())
    };

    write_bytes(&mut w, &mut pos, b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n")?;

    // Obj 1: Catalog
    offsets[1] = pos;
    write_bytes(&mut w, &mut pos, b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")?;

    // Obj 2: Pages
    offsets[2] = pos;
    let kids: Vec<String> = (0..n).map(|i| format!("{} 0 R", 3 + i * 3)).collect();
    let pages_obj = format!(
        "2 0 obj\n<< /Type /Pages /Kids [{}] /Count {} >>\nendobj\n",
        kids.join(" "),
        n
    );
    write_bytes(&mut w, &mut pos, pages_obj.as_bytes())?;

    // Page objects
    for (i, (iw, ih, jpg)) in encoded.iter().enumerate() {
        let page_id = 3 + i * 3;
        let img_id = 4 + i * 3;
        let cnt_id = 5 + i * 3;

        // Convert pixels to PDF points at 150 DPI (72 pt / 150 px)
        let pt_w = (*iw as f64) * 72.0 / 150.0;
        let pt_h = (*ih as f64) * 72.0 / 150.0;

        offsets[page_id] = pos;
        let page_str = format!(
            "{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pt_w:.2} {pt_h:.2}] \
             /Resources << /XObject << /Im0 {img_id} 0 R >> >> /Contents {cnt_id} 0 R >>\nendobj\n"
        );
        write_bytes(&mut w, &mut pos, page_str.as_bytes())?;

        offsets[img_id] = pos;
        let img_header = format!(
            "{img_id} 0 obj\n<< /Type /XObject /Subtype /Image /Width {iw} /Height {ih} \
             /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {} >>\nstream\n",
            jpg.len()
        );
        write_bytes(&mut w, &mut pos, img_header.as_bytes())?;
        write_bytes(&mut w, &mut pos, jpg)?;
        write_bytes(&mut w, &mut pos, b"\nendstream\nendobj\n")?;

        offsets[cnt_id] = pos;
        let stream = format!("q\n{pt_w:.2} 0 0 {pt_h:.2} 0 0 cm\n/Im0 Do\nQ\n");
        let cnt_str = format!(
            "{cnt_id} 0 obj\n<< /Length {} >>\nstream\n{stream}endstream\nendobj\n",
            stream.len()
        );
        write_bytes(&mut w, &mut pos, cnt_str.as_bytes())?;
    }

    // XRef table
    let xref_pos = pos;
    let xref_header = format!("xref\n0 {}\n0000000000 65535 f \n", total_objs + 1);
    write_bytes(&mut w, &mut pos, xref_header.as_bytes())?;
    for obj_id in 1..=total_objs {
        let line = format!("{:010} 00000 n \n", offsets[obj_id]);
        write_bytes(&mut w, &mut pos, line.as_bytes())?;
    }

    let trailer = format!(
        "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n",
        total_objs + 1
    );
    write_bytes(&mut w, &mut pos, trailer.as_bytes())?;
    w.flush().map_err(|e| e.to_string())?;
    Ok(())
}

pub fn write_rgba_pages_to_pdf(pages: &[RgbaImage], output_path: &Path) -> Result<(), String> {
    let dyn_imgs: Vec<DynamicImage> = pages
        .iter()
        .map(|p| DynamicImage::ImageRgba8(p.clone()))
        .collect();
    write_images_to_pdf(&dyn_imgs, output_path)
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::Rgba;

    #[test]
    fn test_pdf_export_valid_structure() {
        let p1 = RgbaImage::from_pixel(200, 120, Rgba([240, 238, 232, 255]));
        let p2 = RgbaImage::from_pixel(200, 120, Rgba([36, 59, 85, 255]));
        let out = std::env::temp_dir().join("foliosnap_test_out.pdf");
        write_rgba_pages_to_pdf(&[p1, p2], &out).unwrap();
        let bytes = std::fs::read(&out).unwrap();
        assert!(bytes.starts_with(b"%PDF-1.4"));
        assert!(bytes.ends_with(b"%%EOF\n"));
        let _ = std::fs::remove_file(&out);
    }
}
