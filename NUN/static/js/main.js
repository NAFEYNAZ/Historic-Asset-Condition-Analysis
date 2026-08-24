/*
 * Main JavaScript utilities for Historic Asset Condition Analysis System
 */

document.addEventListener('DOMContentLoaded', () => {
  // Image Upload Preview handler
  const imageInput = document.getElementById('inspection-image-input');
  const imagePreviewContainer = document.getElementById('image-preview-container');
  const imagePreviewImg = document.getElementById('image-preview');

  if (imageInput && imagePreviewImg) {
    imageInput.addEventListener('change', (e) => {
      const file = e.target.files[0];
      if (file) {
        const reader = new FileReader();
        reader.onload = (event) => {
          imagePreviewImg.src = event.target.result;
          if (imagePreviewContainer) {
            imagePreviewContainer.style.display = 'block';
          }
        };
        reader.readAsDataURL(file);
      }
    });
  }

  // Auto-dismiss alerts after 6 seconds
  const alerts = document.querySelectorAll('.alert');
  alerts.forEach(alert => {
    setTimeout(() => {
      alert.style.opacity = '0';
      alert.style.transition = 'opacity 0.5s ease';
      setTimeout(() => alert.remove(), 500);
    }, 6000);
  });
});
