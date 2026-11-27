program conversion_probe
  use iso_fortran_env, only: int8, int16, int32, int64, real32, real64, iostat_end
  implicit none
  integer :: unit, ios, kind, width, digits, charlen, textlen, i, code
  integer(int8) :: i1
  integer(int16) :: i2
  integer(int32) :: i4
  integer(int64) :: i8
  integer(kind=16) :: i16
  real(real32) :: r4
  real(real64) :: r8
  logical(kind=1) :: l1
  logical(kind=2) :: l2
  logical(kind=4) :: l4
  logical(kind=8) :: l8
  logical(kind=16) :: l16
  character(len=1024) :: path
  character(len=128) :: identifier
  character(len=16) :: family, edit, decimal, blank, pad
  character(len=32) :: rounding
  character(len=80) :: fmt
  ! Fixed buffers avoid the compiler's -fno-automatic deferred-length
  ! substring issue in the transport code. The READ receives the exact slice.
  character(len=16384) :: text
  character(len=32768) :: hex, result
  call get_command_argument(1, path)
  open(newunit=unit, file=trim(path), status='old', action='read')
  do
    read(unit, *, iostat=ios) identifier, family, kind, edit, width, digits, &
                            decimal, blank, rounding, pad, charlen, textlen
    if (ios == iostat_end) exit
    if (ios /= 0) error stop 'Invalid conversion control record'
    if (textlen < 0 .or. textlen > len(text)) error stop 'Probe input is too long'
    hex = ''
    read(unit, '(A)', iostat=ios) hex
    if (ios /= 0) error stop 'Missing conversion input record'
    text = ''
    do i = 1, textlen
      read(hex(2*i-1:2*i), '(Z2)', iostat=ios) code
      if (ios /= 0) error stop 'Invalid conversion input hex'
      text(i:i) = achar(code)
    end do
    fmt = ''
    if (edit == 'A' .and. width == -1) then
      fmt = '(A)'
    else if (edit == 'I' .or. edit == 'A') then
      write(fmt, '("(",A,I0,")")') trim(edit), width
    else if (edit /= 'LIST') then
      write(fmt, '("(",A,I0,".",I0,")")') trim(edit), width, digits
    end if
    result = ''
    select case(trim(family))
    case('integer')
      select case(kind)
      case(1)
        call read_i1()
        if (ios == 0) then
          write(result, '(I0)') i1
        end if
      case(2)
        call read_i2()
        if (ios == 0) then
          result = repeat(' ', 64)
          write(result, '(I0)') i2
        end if
      case(4)
        call read_i4()
        if (ios == 0) then
          result = repeat(' ', 64)
          write(result, '(I0)') i4
        end if
      case(8)
        call read_i8()
        if (ios == 0) then
          result = repeat(' ', 64)
          write(result, '(I0)') i8
        end if
      case(16)
        call read_i16()
        if (ios == 0) then
          result = repeat(' ', 64)
          write(result, '(I0)') i16
        end if
      case default
        error stop 'Unsupported integer probe kind'
      end select
    case('real')
      select case(kind)
      case(4)
        call read_r4()
        if (ios == 0) then
          result = repeat(' ', 8)
          write(result, '(Z8.8)') transfer(r4, 0_int32)
        end if
      case(8)
        call read_r8()
        if (ios == 0) then
          result = repeat(' ', 16)
          write(result, '(Z16.16)') transfer(r8, 0_int64)
        end if
      case default
        error stop 'Unsupported real probe kind'
      end select
    case('logical')
      select case(kind)
      case(1)
        call read_l1()
        if (ios == 0) result = merge('T', 'F', l1)
      case(2)
        call read_l2()
        if (ios == 0) result = merge('T', 'F', l2)
      case(4)
        call read_l4()
        if (ios == 0) result = merge('T', 'F', l4)
      case(8)
        call read_l8()
        if (ios == 0) result = merge('T', 'F', l8)
      case(16)
        call read_l16()
        if (ios == 0) result = merge('T', 'F', l16)
      case default
        error stop 'Unsupported logical probe kind'
      end select
    case('character')
      call read_character(charlen)
    case default
      error stop 'Unsupported conversion probe family'
    end select
    if (ios == 0) then
      write(*, '(A)') trim(identifier) // ' OK:' // trim(result)
    else if (ios == iostat_end) then
      write(*, '(A)') trim(identifier) // ' EOF'
    else
      write(*, '(A)') trim(identifier) // ' ERROR'
    end if
  end do
  close(unit)
contains
  subroutine read_character(n)
    integer, intent(in) :: n
    character(len=n) :: value
    integer :: j
    if (edit == 'LIST') then
      read(text(:textlen), *, pad=pad, iostat=ios) value
    else
      read(text(:textlen), fmt, pad=pad, iostat=ios) value
    end if
    if (ios == 0) then
      result = ''
      do j = 1, n
        write(result(2*j-1:2*j), '(Z2.2)') iachar(value(j:j))
      end do
    end if
  end subroutine read_character
  subroutine read_i1()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i1
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i1
    end if
  end subroutine read_i1
  subroutine read_i2()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i2
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i2
    end if
  end subroutine read_i2
  subroutine read_i4()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i4
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i4
    end if
  end subroutine read_i4
  subroutine read_i8()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i8
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i8
    end if
  end subroutine read_i8
  subroutine read_i16()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i16
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) i16
    end if
  end subroutine read_i16
  subroutine read_r4()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) r4
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) r4
    end if
  end subroutine read_r4
  subroutine read_r8()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) r8
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) r8
    end if
  end subroutine read_r8
  subroutine read_l1()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l1
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l1
    end if
  end subroutine read_l1
  subroutine read_l2()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l2
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l2
    end if
  end subroutine read_l2
  subroutine read_l4()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l4
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l4
    end if
  end subroutine read_l4
  subroutine read_l8()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l8
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l8
    end if
  end subroutine read_l8
  subroutine read_l16()
    if (edit == 'LIST') then
      read(text(:textlen), *, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l16
    else
      read(text(:textlen), fmt, decimal=decimal, blank=blank, round=rounding, pad=pad, iostat=ios) l16
    end if
  end subroutine read_l16
end program conversion_probe
