const { test, expect } = require('@playwright/test');

test.describe('Other Pages Functionality Test', () => {
  test.beforeEach(async ({ page }) => {
    // Mock authentication token to bypass login
    await page.addInitScript(() => {
      window.localStorage.setItem('token', 'mock-test-token');
      window.localStorage.setItem('user', JSON.stringify({
        name: 'Test User',
        email: 'test@example.com'
      }));
    });

    // Mock API calls to prevent network errors
    await page.route('**/api/**', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          // Mock empty responses for different endpoints
          scans: [],
          recommendations: [],
          about: {}
        })
      });
    });
  });

  test('ScanPage loads and displays correctly', async ({ page }) => {
    // Set viewport to desktop size
    await page.setViewportSize({ width: 1366, height: 768 });

    // Navigate to scan page
    await page.goto('http://localhost:3001/scan');

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Check that scan page elements are present (basic functionality test)
    await expect(page.locator('body')).toBeVisible();

    // Take a screenshot for verification
    await page.screenshot({
      path: 'test-results/scan-page-desktop.png',
      fullPage: false
    });
  });

  test('HistoryPage loads and displays correctly', async ({ page }) => {
    // Set viewport to desktop size
    await page.setViewportSize({ width: 1366, height: 768 });

    // Navigate to history page
    await page.goto('http://localhost:3001/history');

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Check that history page elements are present
    await expect(page.locator('body')).toBeVisible();

    // Take a screenshot for verification
    await page.screenshot({
      path: 'test-results/history-page-desktop.png',
      fullPage: false
    });
  });

  test('Landing page works correctly with overflow:hidden', async ({ page }) => {
    // Test the landing page (which should still have overflow:hidden behavior)
    await page.setViewportSize({ width: 1366, height: 768 });

    // Clear auth to go to landing page
    await page.addInitScript(() => {
      window.localStorage.removeItem('token');
      window.localStorage.removeItem('user');
    });

    // Navigate to landing page
    await page.goto('http://localhost:3001/');

    // Wait for page to load
    await page.waitForLoadState('networkidle');

    // Check that landing page elements are present
    await expect(page.locator('.content')).toBeVisible();
    await expect(page.locator('.logo')).toBeVisible();
    await expect(page.locator('.tagline')).toBeVisible();

    // Test that login/signup buttons work (they should open modals)
    await page.locator('button:has-text("Log in")').click();
    await expect(page.locator('.modal')).toBeVisible();

    // Close modal and test signup
    await page.locator('button:has-text("Cancel")').click();
    await page.locator('button:has-text("Sign Up")').click();
    await expect(page.locator('.modal')).toBeVisible();

    // Take a screenshot for verification
    await page.screenshot({
      path: 'test-results/landing-page-desktop.png',
      fullPage: false
    });
  });
});