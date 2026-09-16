import io,json,unittest
from unittest.mock import patch
from pilot.credentials import validate_credentials,CredentialInputError
from pilot.projectx import ProjectX,ProjectXError

class Response(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*args):pass

class LoginTests(unittest.TestCase):
    def test_key_passed_without_alteration(self):
        key='example_Test-key_1234567890'
        api=ProjectX('user',key)
        with patch('pilot.projectx.urlopen',return_value=Response(b'{"success":true,"errorCode":0,"token":"fake-session"}')) as request:
            api.login()
            body=json.loads(request.call_args.args[0].data)
            self.assertEqual(body,{'userName':'user','apiKey':key})
            self.assertEqual(api.token,'fake-session')
    def test_ctrl_v_is_rejected_before_network(self):
        with patch('pilot.projectx.urlopen') as request:
            with self.assertRaises(ProjectXError):ProjectX('user','\x16').login()
            request.assert_not_called()
    def test_invisible_character_rejected(self):
        with self.assertRaises(CredentialInputError):validate_credentials('user','key\u200bvalue')
    def test_embedded_newline_rejected(self):
        with self.assertRaises(CredentialInputError):validate_credentials('user','key\nvalue')
    def test_empty_key_rejected(self):
        with self.assertRaises(CredentialInputError):validate_credentials('user','')
    def test_outer_whitespace_removed(self):
        self.assertEqual(validate_credentials(' user ',' key-value\r\n'),('user','key-value'))
    def test_quotes_rejected(self):
        with self.assertRaises(CredentialInputError):validate_credentials('user','"key-value"')
    def test_error_never_echoes_raw_message_or_key(self):
        key='do-not-print-this-secret'
        reply=json.dumps({'success':False,'errorCode':3,'errorMessage':key}).encode()
        with patch('pilot.projectx.urlopen',return_value=Response(reply)),self.assertRaises(ProjectXError) as error:
            ProjectX('user',key).login()
        self.assertNotIn(key,str(error.exception));self.assertIn('Login error 3',str(error.exception))
    def test_subscription_error_explained(self):
        with patch('pilot.projectx.urlopen',return_value=Response(b'{"success":false,"errorCode":9}')),self.assertRaises(ProjectXError) as error:
            ProjectX('user','fake-key').login()
        self.assertIn('linked',str(error.exception))

if __name__=='__main__':unittest.main()
