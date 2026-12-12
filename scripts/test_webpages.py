import urllib.request
import urllib.error
import json
import sys

def main():
    # Authenticate with Django API
    login_req = urllib.request.Request(
        'http://localhost:8000/api/auth/login/',
        data=json.dumps({'email': 'admin@example.com', 'password': 'admin123'}).encode(),
        headers={'Content-Type': 'application/json'}
    )
    try:
        resp = urllib.request.urlopen(login_req)
        cookies = resp.headers.get_all('Set-Cookie')
        cookie_header = '; '.join([c.split(';')[0] for c in cookies])
    except Exception as e:
        print(f"Error logging in: {e}")
        sys.exit(1)

    test_pages = [
        '/',
        '/login',
        '/customers',
        '/customers/create',
        '/development-samples',
        '/development-samples/create',
        '/sales',
        '/sales/create',
        '/sales/9',
        '/production/requests',
        '/production/requests/create',
        '/production/job-cards',
        '/production/job-cards/create',
        '/production/job-cards/40',
        '/production/batches/57',
        '/inspection',
        '/inspection/create',
        '/inspection/26',
        '/packing/packets',
        '/packing/packets/create',
        '/dispatch',
        '/dispatch/create',
        '/inventory',
        '/inventory/ledger',
        '/products',
        '/products/create',
        '/products/1',
        '/raw-materials',
        '/raw-materials/create',
        '/purchase-orders',
        '/purchase-orders/create',
        '/grns',
        '/grns/create',
        '/vendors',
        '/vendors/new',
        '/material-sources',
        '/material-sources/create',
    ]

    results = []
    for path in test_pages:
        url = f'http://localhost:3000{path}'
        try:
            req = urllib.request.Request(url, headers={'Cookie': cookie_header})
            r = urllib.request.urlopen(req, timeout=15)
            body = r.read().decode('utf-8', errors='ignore')
            is_error = 'Failed to load' in body or 'This page could not be found' in body
            results.append((path, r.status, len(body), 'ERROR_IN_BODY' if is_error else 'OK'))
        except urllib.error.HTTPError as e:
            results.append((path, e.code, 0, f'HTTP_ERROR: {e.reason}'))
        except Exception as e:
            results.append((path, 0, 0, f'EXCEPTION: {str(e)[:40]}'))

    header = f"{'Path':<35} | {'Status':<6} | {'Size':<8} | {'Result':<15}"
    print(header)
    print('-' * len(header))
    failed_count = 0
    for path, status, size, res in results:
        print(f"{path:<35} | {status:<6} | {size:<8} | {res:<15}")
        if res != 'OK':
            failed_count += 1
    print('-' * len(header))
    print(f"Total Tested: {len(results)}, Passed: {len(results) - failed_count}, Failed: {failed_count}")

if __name__ == '__main__':
    main()
